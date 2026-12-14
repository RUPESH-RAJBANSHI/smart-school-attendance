import streamlit as st

from database.connection import DATABASE_PATH, SessionLocal, engine
from database.models import FaceEnrollment, StaffUser, Student
from services.authentication import (
    create_staff_user,
    list_staff_users,
    set_staff_user_active,
)
from services.face_enrollment_storage import (
    PERSISTENT_STORAGE_MODE,
    get_face_storage_mode,
)
from services.database_backup import (
    MAX_BACKUP_SIZE_BYTES,
    create_database_backup,
    restore_database,
)


def render_settings_page(current_user_id: int) -> None:
    st.title("System settings")
    storage_mode = get_face_storage_mode()
    st.subheader("Face enrollment storage")
    if storage_mode == PERSISTENT_STORAGE_MODE:
        st.warning(
            "Persistent mode is enabled. Templates are encrypted in SQLite. "
            "Keep the encryption key separate from database backups."
        )
    else:
        st.info(
            "Session-only mode is active. Face templates are not persisted "
            "for new enrollments. Previously persisted records are not loaded "
            "for matching and remain available below for admin deletion."
        )
    _render_enrollment_records()

    st.divider()
    st.subheader("Staff accounts")
    with st.form("create_staff_account"):
        username = st.text_input("New username")
        password = st.text_input("Temporary password", type="password")
        confirm_password = st.text_input(
            "Confirm temporary password",
            type="password",
        )
        role = st.selectbox("Role", ["staff", "admin"])
        submitted = st.form_submit_button("Create account")

    if submitted:
        if password != confirm_password:
            st.error("The passwords do not match.")
        else:
            try:
                create_staff_user(username, password, role)
            except ValueError as error:
                st.error(str(error))
            else:
                st.success("Staff account created.")
                st.rerun()

    users = list_staff_users()
    if users:
        st.dataframe(
            [
                {
                    "Username": user.username,
                    "Role": user.role,
                    "Active": user.is_active,
                }
                for user in users
            ],
            hide_index=True,
        )
        selectable_users = [
            user for user in users if user.id != current_user_id
        ]
        if selectable_users:
            selected_user = st.selectbox(
                "Staff account",
                options=selectable_users,
                format_func=lambda user: f"{user.username} ({user.role})",
            )
            target_active = st.checkbox(
                "Account is active",
                value=selected_user.is_active,
            )
            if st.button("Update account access"):
                try:
                    set_staff_user_active(
                        selected_user.id,
                        target_active,
                        current_user_id,
                    )
                except ValueError as error:
                    st.error(str(error))
                else:
                    st.success("Staff account access updated.")
                    st.rerun()

    st.divider()
    st.subheader("Database backup and restore")
    st.caption(
        "Backups contain student and attendance data, staff accounts, and "
        "encrypted face templates. Keep the face-template encryption key "
        "separately and securely."
    )
    if st.button("Prepare database backup"):
        try:
            st.session_state["prepared_database_backup"] = (
                create_database_backup(DATABASE_PATH)
            )
        except (RuntimeError, ValueError) as error:
            st.session_state.pop("prepared_database_backup", None)
            st.error(str(error))

    backup_bytes = st.session_state.get("prepared_database_backup")
    if backup_bytes is not None:
        st.download_button(
            "Download database backup",
            data=backup_bytes,
            file_name="school_attendance_backup.db",
            mime="application/vnd.sqlite3",
        )

    st.warning(
        "Restoring replaces the current database. Download a backup first and "
        "ensure no other app instance is using this database."
    )
    restore_file = st.file_uploader(
        "SQLite backup to restore",
        type=["db", "sqlite", "sqlite3"],
        max_upload_size=MAX_BACKUP_SIZE_BYTES // (1024 * 1024),
    )
    confirmation = st.text_input(
        "Type RESTORE to confirm database replacement"
    )
    if st.button(
        "Restore database",
        type="secondary",
        disabled=restore_file is None or confirmation != "RESTORE",
    ):
        try:
            restore_database(
                restore_file.getvalue(),
                DATABASE_PATH,
                engine,
            )
        except (RuntimeError, ValueError) as error:
            st.error(str(error))
        else:
            st.session_state.pop("student_face_templates", None)
            st.session_state.pop("prepared_database_backup", None)
            st.success("Database restored. Sign in again to continue.")
            st.session_state.pop("authenticated_user", None)
            st.rerun()


def _render_enrollment_records() -> None:
    db = SessionLocal()
    try:
        records = (
            db.query(FaceEnrollment, Student, StaffUser)
            .join(Student, FaceEnrollment.student_id == Student.id)
            .join(
                StaffUser,
                FaceEnrollment.consent_recorded_by == StaffUser.id,
            )
            .order_by(FaceEnrollment.created_at.desc(), FaceEnrollment.id.desc())
            .all()
        )
        record_rows = [
            (
                enrollment.id,
                student.student_code,
                student.full_name,
                enrollment.model_version,
                enrollment.consent_version,
                enrollment.consent_recorded_at,
                staff.username,
            )
            for enrollment, student, staff in records
        ]
    finally:
        db.close()

    st.subheader("Persistent enrollment records")
    if not record_rows:
        st.info("There are no persistent face enrollments.")
        return

    st.dataframe(
        [
            {
                "Student ID": student_code,
                "Name": name,
                "Model": model_version,
                "Consent record": consent_version,
                "Recorded at": consent_at,
                "Recorded by": username,
            }
            for (
                _,
                student_code,
                name,
                model_version,
                consent_version,
                consent_at,
                username,
            ) in record_rows
        ],
        hide_index=True,
    )
    selected_id = st.selectbox(
        "Enrollment to delete",
        options=[row[0] for row in record_rows],
        format_func=lambda enrollment_id: next(
            f"{row[1]} - {row[2]} (enrollment {row[0]})"
            for row in record_rows
            if row[0] == enrollment_id
        ),
    )
    confirm_delete = st.checkbox(
        "I confirm permanent deletion of this face enrollment."
    )
    if st.button("Delete face enrollment", disabled=not confirm_delete):
        db = SessionLocal()
        try:
            enrollment = db.query(FaceEnrollment).filter_by(
                id=selected_id
            ).first()
            if enrollment is None:
                st.error("The enrollment record no longer exists.")
                return
            db.delete(enrollment)
            db.commit()
        finally:
            db.close()
        st.success("Face enrollment deleted.")
        st.rerun()
