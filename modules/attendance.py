from datetime import date, datetime

import cv2
import pandas as pd
import streamlit as st
from sqlalchemy.exc import IntegrityError

from database.connection import SessionLocal
from database.models import Attendance, Student
from modules.camera import capture_live_camera_sample
from services.video_face_detection import detect_faces_in_video


def _clear_live_attendance_detection():
    st.session_state.live_attendance_detection = None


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
    st.caption("Use the live camera feed to check face presence for attendance.")
    st.warning(
        "Face detection does not identify a student. Staff must select and "
        "confirm the student. Live video and face data are not saved to the database."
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
    st.session_state.setdefault("live_attendance_detection", None)
    video_source = st.segmented_control(
        "Attendance video source",
        ["Live camera", "Upload a video"],
        default="Live camera",
        key="attendance_video_source",
        on_change=_clear_live_attendance_detection,
        required=True,
    )

    live_detection = st.session_state.live_attendance_detection
    attendance_video = None

    if video_source == "Live camera":
        camera_url = st.text_input(
            "Android camera address",
            placeholder="http://192.168.1.3:8080",
            key="attendance_camera_url",
        )
        st.caption(
            "Enter the camera's base address; the app adds /video. "
            "Capture a five-second live sample before marking attendance."
        )

        if st.button(
            "Take 5-second live attendance video",
            key="record_live_attendance",
            width="stretch",
        ):
            st.session_state.live_attendance_detection = None
            live_detection = None

            if not camera_url.strip():
                st.error("Enter your Android camera address.")
            else:
                preview_placeholder = st.empty()
                progress = st.progress(
                    0,
                    text="Connecting to the Android camera...",
                )

                def show_live_sample(frame, sampled, total):
                    preview_placeholder.image(
                        cv2.cvtColor(frame, cv2.COLOR_BGR2RGB),
                        channels="RGB",
                        alt="Live attendance camera preview",
                        width="stretch",
                    )
                    progress.progress(
                        sampled / total,
                        text=f"Checking live video frame {sampled} of {total}",
                    )

                try:
                    live_detection = capture_live_camera_sample(
                        camera_url,
                        on_sample=show_live_sample,
                    )
                    progress.progress(
                        1.0,
                        text="Live video check complete.",
                    )
                    st.session_state.live_attendance_detection = live_detection
                    if live_detection.frames_with_faces:
                        st.success(
                            "Live video captured; a face was detected in "
                            f"{live_detection.frames_with_faces} of "
                            f"{live_detection.frames_checked} frames."
                        )
                    else:
                        st.warning(
                            "No face was detected. Record another live video."
                        )
                except ValueError as error:
                    st.error(str(error))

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
        if video_source == "Upload a video":
            attendance_video = st.file_uploader(
                "Attendance video",
                type=["mp4", "mov", "avi", "mkv", "webm"],
                max_upload_size=25,
                help=(
                    "Record a short clip up to 20 seconds. "
                    "It is not saved as an attendance record."
                ),
            )
        else:
            st.caption("The live sample above will be checked when marking present.")
        permission_confirmed = st.checkbox(
            "I have permission to process this video.",
        )
        identity_confirmed = st.checkbox(
            "I verified that the selected student is in this video.",
        )
        submitted = st.form_submit_button(
            (
                "Mark present after live video check"
                if video_source == "Live camera"
                else "Check video and mark present"
            ),
            type="primary",
            width="stretch",
        )

    if submitted:
        if video_source not in ("Live camera", "Upload a video"):
            st.error("Choose a video source before recording attendance.")
        elif video_source == "Upload a video" and attendance_video is None:
            st.error("Upload a short attendance video to continue.")
        elif video_source == "Live camera" and live_detection is None:
            st.error("Capture a live video before marking attendance.")
        elif not permission_confirmed or not identity_confirmed:
            st.error(
                "Confirm permission and verify the student's identity before recording."
            )
        else:
            try:
                detection = (
                    detect_faces_in_video(
                        attendance_video.getvalue(),
                        attendance_video.name,
                    )
                    if video_source == "Upload a video"
                    else live_detection
                )
            except ValueError as error:
                st.error(str(error))
            else:
                if detection is None:
                    st.error("The video check is missing. Capture or upload a video.")
                elif detection.frames_with_faces == 0:
                    st.error(
                        "No face was detected. Attendance was not recorded."
                    )
                else:
                    recorded, message = record_attendance(selected_student_id)
                    if recorded:
                        st.session_state.live_attendance_detection = None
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
