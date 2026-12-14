import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from database.connection import Base
from database.models import StaffUser, Student
from services.database_backup import (
    create_database_backup,
    restore_database,
)


class DatabaseBackupTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.directory_path = Path(self.directory.name)
        self.source_path = self.directory_path / "source.db"
        self.target_path = self.directory_path / "target.db"
        self.source_engine = create_engine(f"sqlite:///{self.source_path}")
        Base.metadata.create_all(self.source_engine)
        with Session(self.source_engine) as db:
            db.add_all(
                [
                    Student(
                        student_code="S-100",
                        full_name="Source Student",
                        class_name="Class 1",
                    ),
                    StaffUser(
                        username="admin",
                        password_hash="test-hash",
                        role="admin",
                        is_active=True,
                    ),
                ]
            )
            db.commit()
        self.target_engine = create_engine(f"sqlite:///{self.target_path}")
        Base.metadata.create_all(self.target_engine)
        with Session(self.target_engine) as db:
            db.add(
                Student(
                    student_code="S-200",
                    full_name="Target Student",
                    class_name="Class 2",
                )
            )
            db.commit()
        self.mode = patch.dict(
            os.environ,
            {"FACE_TEMPLATE_STORAGE_MODE": "session"},
            clear=False,
        )
        self.mode.start()
        self.addCleanup(self.mode.stop)

    def tearDown(self):
        self.source_engine.dispose()
        self.target_engine.dispose()
        self.directory.cleanup()

    def test_backup_restore_replaces_database_after_validation(self):
        payload = create_database_backup(self.source_path)

        restore_database(
            payload,
            self.target_path,
            self.target_engine,
        )

        connection = sqlite3.connect(str(self.target_path))
        try:
            student_codes = {
                row[0]
                for row in connection.execute(
                    "SELECT student_code FROM students"
                )
            }
        finally:
            connection.close()
        self.assertEqual(student_codes, {"S-100"})

    def test_invalid_backup_preserves_existing_database(self):
        original_bytes = self.target_path.read_bytes()

        with self.assertRaises(ValueError):
            restore_database(
                b"not a sqlite database",
                self.target_path,
                self.target_engine,
            )

        self.assertEqual(self.target_path.read_bytes(), original_bytes)


if __name__ == "__main__":
    unittest.main()
