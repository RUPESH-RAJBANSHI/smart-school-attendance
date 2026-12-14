import os
from pathlib import Path
import sqlite3
import tempfile

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database.connection import Base
from services.face_enrollment_storage import (
    PERSISTENT_STORAGE_MODE,
    get_face_storage_mode,
    load_persistent_templates,
)

MAX_BACKUP_SIZE_BYTES = 100 * 1024 * 1024
REQUIRED_COLUMNS = {
    "students": {"id", "student_code", "full_name", "class_name"},
    "attendance": {
        "id",
        "student_id",
        "attendance_date",
        "attendance_time",
        "status",
    },
    "staff_users": {
        "id",
        "username",
        "password_hash",
        "role",
        "is_active",
    },
    "face_enrollments": {
        "id",
        "student_id",
        "template_ciphertext",
        "model_version",
        "consent_version",
        "consent_recorded_at",
        "consent_recorded_by",
    },
}


def create_database_backup(database_path: Path) -> bytes:
    if not database_path.is_file():
        raise ValueError("The application database does not exist.")

    backup_path = None
    source = None
    destination = None
    try:
        with tempfile.NamedTemporaryFile(
            suffix=".db",
            delete=False,
            dir=database_path.parent,
        ) as backup_file:
            backup_path = Path(backup_file.name)

        source_uri = database_path.resolve().as_uri() + "?mode=ro"
        source = sqlite3.connect(source_uri, uri=True)
        destination = sqlite3.connect(str(backup_path))
        source.backup(destination)
        destination.close()
        destination = None
        return backup_path.read_bytes()
    except (OSError, sqlite3.Error) as error:
        raise RuntimeError("The SQLite database backup could not be created.") from error
    finally:
        if destination is not None:
            destination.close()
        if source is not None:
            source.close()
        if backup_path is not None:
            backup_path.unlink(missing_ok=True)


def _validate_backup_file(backup_path: Path) -> None:
    uri = backup_path.resolve().as_uri() + "?mode=ro&immutable=1"
    connection = None
    try:
        connection = sqlite3.connect(uri, uri=True)
        integrity = connection.execute("PRAGMA integrity_check").fetchone()
        if integrity is None or integrity[0] != "ok":
            raise ValueError("The uploaded database failed SQLite integrity checks.")

        objects = connection.execute(
            "SELECT type, name, sql FROM sqlite_master "
            "WHERE type IN ('table', 'trigger')"
        ).fetchall()
        if any(object_type == "trigger" for object_type, _, _ in objects):
            raise ValueError("Database backups containing triggers are not accepted.")
        if any(
            object_type == "table"
            and sql is not None
            and "VIRTUAL TABLE" in sql.upper()
            for object_type, _, sql in objects
        ):
            raise ValueError("Database backups containing virtual tables are not accepted.")

        table_names = {
            name for object_type, name, _ in objects if object_type == "table"
        }
        missing_tables = set(REQUIRED_COLUMNS) - table_names
        if missing_tables:
            raise ValueError(
                "The uploaded database is missing required tables: "
                + ", ".join(sorted(missing_tables))
            )

        for table_name, required_columns in REQUIRED_COLUMNS.items():
            columns = {
                row[1]
                for row in connection.execute(
                    f"PRAGMA table_info({table_name})"
                )
            }
            missing_columns = required_columns - columns
            if missing_columns:
                raise ValueError(
                    f"The {table_name} table is missing required columns: "
                    + ", ".join(sorted(missing_columns))
                )

        foreign_key_errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()
        if foreign_key_errors:
            raise ValueError("The uploaded database has invalid foreign keys.")
    except sqlite3.Error as error:
        raise ValueError("The uploaded file is not a valid SQLite backup.") from error
    finally:
        if connection is not None:
            connection.close()


def _validate_encrypted_enrollments(backup_path: Path) -> None:
    if get_face_storage_mode() != PERSISTENT_STORAGE_MODE:
        return

    validation_engine = create_engine(f"sqlite:///{backup_path}")
    try:
        with Session(validation_engine) as db:
            load_persistent_templates(db)
    except SQLAlchemyError as error:
        raise ValueError(
            "Face enrollments in this backup could not be read."
        ) from error
    finally:
        validation_engine.dispose()


def restore_database(
    payload: bytes,
    database_path: Path,
    engine,
) -> None:
    if not payload:
        raise ValueError("Choose a database backup file first.")
    if len(payload) > MAX_BACKUP_SIZE_BYTES:
        raise ValueError("The database backup exceeds the 100 MB limit.")

    temporary_path = None
    safety_path = None
    preserve_safety_copy = False
    try:
        with tempfile.NamedTemporaryFile(
            suffix=".db",
            delete=False,
            dir=database_path.parent,
        ) as backup_file:
            temporary_path = Path(backup_file.name)
            backup_file.write(payload)

        _validate_backup_file(temporary_path)
        _validate_encrypted_enrollments(temporary_path)

        if database_path.exists():
            with tempfile.NamedTemporaryFile(
                suffix=".db",
                delete=False,
                dir=database_path.parent,
            ) as safety_file:
                safety_path = Path(safety_file.name)
            safety_path.write_bytes(create_database_backup(database_path))

        engine.dispose()
        try:
            os.replace(temporary_path, database_path)
            temporary_path = None
            Base.metadata.create_all(bind=engine)
        except (OSError, SQLAlchemyError) as error:
            if safety_path is not None:
                try:
                    os.replace(safety_path, database_path)
                except OSError as rollback_error:
                    preserve_safety_copy = True
                    raise RuntimeError(
                        "Database restore and automatic rollback both failed. "
                        f"The previous database copy remains at {safety_path}."
                    ) from rollback_error
                else:
                    safety_path = None
                    engine.dispose()
            raise RuntimeError(
                "Database restore failed. The previous database was preserved."
            ) from error
    except OSError as error:
        raise RuntimeError(
            "The database backup could not be staged for restore."
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        if safety_path is not None and not preserve_safety_copy:
            safety_path.unlink(missing_ok=True)
