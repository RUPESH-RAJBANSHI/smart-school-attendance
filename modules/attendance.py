from datetime import date, datetime

import pandas as pd
import streamlit as st
from sqlalchemy.exc import IntegrityError

from database.connection import SessionLocal
from database.models import Attendance, Student
from services.video_face_detection import detect_faces_in_video


def record_attendance(student_id: int) -> tuple[bool, str]:
    db = SessionLocal()
    today = date.today()

    try:
        student = db.query(Student).filter_by(id=student_id).first()
        if student is None:
            return False, "The selected student no longer exists."

        existing = db.query(Attendance).filter_by(
            student_id=student.id,
            attendance_date=today,
        ).first()
        if existing:
            return False, f"{student.full_name} is already marked present today."

        db.add(
            Attendance(
                student_id=student.id,
                attendance_date=today,
                attendance_time=datetime.now().time().replace(microsecond=0),
                status="Present",
            )
        )
        db.commit()
        return True, f"{student.full_name} marked present."
    except IntegrityError:
        db.rollback()
        return False, "Attendance has already been recorded today."
    finally:
        db.close()


def render_attendance_page():
    st.title("Attendance management")
    st.caption("Detect face presence in a short video; staff confirms the student.")
    st.warning(
        "Face detection does not identify a student. Select the student only "
        "after verifying the video. Videos and face data are not saved to the database."
    )

    db = SessionLocal()
    try:
        students = db.query(Student).order_by(Student.full_name).all()
    finally:
        db.close()

    if not students:
        st.info("Register a student before recording attendance.")
        return

    student_ids = [student.id for student in students]

    with st.form("video_attendance"):
        selected_student_id = st.selectbox(
            "Student confirmed by staff",
            options=student_ids,
            format_func=lambda student_id: next(
                f"{student.student_code} - {student.full_name}"
                for student in students
                if student.id == student_id
            ),
        )
        attendance_video = st.file_uploader(
            "Attendance video",
            type=["mp4", "mov", "avi", "mkv", "webm"],
            max_upload_size=25,
            help=(
                "Record a short clip up to 20 seconds. "
                "It is not saved as an attendance record."
            ),
        )
        permission_confirmed = st.checkbox(
            "I have permission to process this video.",
        )
        identity_confirmed = st.checkbox(
            "I verified that the selected student is in this video.",
        )
        submitted = st.form_submit_button(
            "Check video and mark present",
            type="primary",
            width="stretch",
        )

    if submitted:
        if attendance_video is None:
            st.error("Upload a short attendance video to continue.")
        elif not permission_confirmed or not identity_confirmed:
            st.error(
                "Confirm permission and verify the student's identity before recording."
            )
        else:
            try:
                detection = detect_faces_in_video(
                    attendance_video.getvalue(),
                    attendance_video.name,
                )
            except ValueError as error:
                st.error(str(error))
            else:
                if detection.frames_with_faces == 0:
                    st.error(
                        "No face was detected. Attendance was not recorded."
                    )
                else:
                    recorded, message = record_attendance(selected_student_id)
                    if recorded:
                        st.success(message)
                        st.caption(
                            f"Face presence was detected in "
                            f"{detection.frames_with_faces} of "
                            f"{detection.frames_checked} sampled frames. "
                            "This does not identify the student."
                        )
                    else:
                        st.warning(message)

    st.divider()
    st.subheader("Today's attendance")
    _render_attendance_records(date.today())


def render_attendance_history_page():
    st.title("Attendance history")
    selected_date = st.date_input("Attendance date", value=date.today())
    _render_attendance_records(selected_date)


def _render_attendance_records(selected_date):
    db = SessionLocal()
    try:
        records = (
            db.query(Attendance, Student)
            .join(Student, Attendance.student_id == Student.id)
            .filter(Attendance.attendance_date == selected_date)
            .order_by(Attendance.attendance_time.desc())
            .all()
        )
    finally:
        db.close()

    if not records:
        st.info("No attendance has been recorded for this date.")
        return

    table = [
        {
            "Student ID": student.student_code,
            "Name": student.full_name,
            "Class": student.class_name,
            "Status": attendance.status,
            "Time": attendance.attendance_time.strftime("%I:%M:%S %p"),
        }
        for attendance, student in records
    ]
    st.dataframe(
        pd.DataFrame(table),
        hide_index=True,
        alt=f"Attendance records for {selected_date.isoformat()}",
    )
