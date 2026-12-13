from datetime import date, datetime
import time

import cv2
import pandas as pd
import streamlit as st
from sqlalchemy.exc import IntegrityError

from database.connection import SessionLocal
from database.models import Attendance, Student
from modules.camera import (
    CameraStream,
    build_camera_stream_url,
)
from services.video_face_detection import (
    detect_faces_in_frame,
    detect_faces_in_video,
)


def _clear_live_attendance_detection():
    stream = st.session_state.get("continuous_attendance_stream")
    if stream is not None:
        stream.stop()
    st.session_state.continuous_attendance_stream = None
    st.session_state.continuous_attendance_marked = False
    st.session_state.continuous_attendance_confirmations = 0
    st.session_state.continuous_attendance_message = ""
    st.session_state.continuous_attendance_last_frame_number = 0
    st.session_state.live_attendance_detection = None


def record_attendance(
    student_id: int,
    status: str = "Present",
) -> tuple[bool, str]:
    allowed_statuses = {"Present", "Absent", "Late", "Leave", "Sick"}
    if status not in allowed_statuses:
        return False, "Invalid attendance status."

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
            return False, f"{student.full_name} already has attendance for today."

        db.add(
            Attendance(
                student_id=student.id,
                attendance_date=today,
                attendance_time=datetime.now().time().replace(microsecond=0),
                status=status,
            )
        )
        db.commit()
        return True, f"{student.full_name} marked {status.lower()}."
    except IntegrityError:
        db.rollback()
        return False, "Attendance has already been recorded today."
    finally:
        db.close()


def record_class_attendance(
    class_name: str,
    status: str = "Present",
) -> tuple[int, int, str]:
    allowed_statuses = {"Present", "Absent", "Late", "Leave", "Sick"}
    if status not in allowed_statuses:
        return 0, 0, "Invalid attendance status."

    db = SessionLocal()
    today = date.today()

    try:
        students = db.query(Student).filter_by(class_name=class_name).all()
        if not students:
            return 0, 0, "No students are registered in this class."

        student_ids = [student.id for student in students]
        existing_ids = {
            attendance.student_id
            for attendance in db.query(Attendance).filter(
                Attendance.attendance_date == today,
                Attendance.student_id.in_(student_ids),
            ).all()
        }

        marked = []
        for student in students:
            if student.id not in existing_ids:
                marked.append(
                    Attendance(
                        student_id=student.id,
                        attendance_date=today,
                        attendance_time=datetime.now().time().replace(microsecond=0),
                        status=status,
                    )
                )

        db.add_all(marked)
        db.commit()

        already_recorded = len(students) - len(marked)
        return (
            len(marked),
            already_recorded,
            f"{len(marked)} student(s) marked {status.lower()} in class {class_name}.",
        )
    except IntegrityError:
        db.rollback()
        return 0, 0, "Attendance could not be recorded for the class."
    finally:
        db.close()


def update_attendance_status(
    attendance_id: int,
    status: str,
) -> tuple[bool, str]:
    allowed_statuses = {"Present", "Absent", "Late", "Leave", "Sick"}
    if status not in allowed_statuses:
        return False, "Invalid attendance status."

    db = SessionLocal()
    try:
        attendance = db.query(Attendance).filter_by(id=attendance_id).first()
        if attendance is None:
            return False, "This attendance record no longer exists."

        attendance.status = status
        db.commit()
        return True, f"Attendance status changed to {status}."
    except IntegrityError:
        db.rollback()
        return False, "Attendance status could not be updated."
    finally:
        db.close()


def delete_attendance(attendance_id: int) -> tuple[bool, str]:
    db = SessionLocal()
    try:
        attendance = db.query(Attendance).filter_by(id=attendance_id).first()
        if attendance is None:
            return False, "This attendance record no longer exists."

        db.delete(attendance)
        db.commit()
        return True, "Attendance record deleted."
    finally:
        db.close()


def render_attendance_page():
    st.title("Attendance management")
    st.caption("Use the live camera feed to check face presence for attendance.")
    st.warning(
        "Face detection does not identify individual students. Live mode may "
        "mark a whole selected class present; uploaded-video mode uses staff "
        "confirmation. Video and face data are not saved to the database."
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
        class_names = sorted(
            {
                student.class_name
                for student in students
                if student.class_name.strip()
            }
        )
        if not class_names:
            st.error("No student classes are registered.")
            return

        selected_class = st.selectbox(
            "Class to mark present",
            options=class_names,
            key="attendance_live_class",
        )
        st.warning(
            "Automatic live mode marks every registered student in the selected "
            "class when any face is detected. It does not identify individual students."
        )
        camera_url = st.text_input(
            "Android camera address",
            placeholder="http://192.168.1.3:8080",
            key="attendance_camera_url",
        )
        st.caption(
            "Enter the camera's base address; the app adds /video. "
            "Start continuous monitoring to mark attendance automatically."
        )

        st.session_state.setdefault("continuous_attendance_stream", None)
        st.session_state.setdefault("continuous_attendance_marked", False)
        st.session_state.setdefault("continuous_attendance_confirmations", 0)
        st.session_state.setdefault("continuous_attendance_message", "")
        st.session_state.setdefault("continuous_attendance_last_frame_number", 0)

        start_col, stop_col = st.columns(2)
        with start_col:
            start_continuous = st.button(
                "Start Continuous Attendance",
                width="stretch",
                key="start_continuous_attendance",
            )
        with stop_col:
            stop_continuous = st.button(
                "Stop Continuous Attendance",
                width="stretch",
                key="stop_continuous_attendance",
            )

        if stop_continuous:
            stream = st.session_state.continuous_attendance_stream
            if stream is not None:
                stream.stop()
            st.session_state.continuous_attendance_stream = None
            st.session_state.continuous_attendance_marked = False
            st.session_state.continuous_attendance_confirmations = 0
            st.session_state.continuous_attendance_message = ""
            st.session_state.continuous_attendance_last_frame_number = 0
            st.rerun()

        if start_continuous:
            if not camera_url.strip():
                st.error("Enter your Android camera address.")
            else:
                try:
                    stream_url = build_camera_stream_url(camera_url)
                except ValueError as error:
                    st.error(str(error))
                else:
                    old_stream = st.session_state.continuous_attendance_stream
                    if old_stream is not None:
                        old_stream.stop()
                    st.session_state.continuous_attendance_stream = None

                    stream = CameraStream(stream_url)
                    if stream.error:
                        st.error(stream.error)
                    else:
                        st.session_state.continuous_attendance_stream = stream
                        st.session_state.continuous_attendance_marked = False
                        st.session_state.continuous_attendance_confirmations = 0
                        st.session_state.continuous_attendance_message = ""
                        st.session_state.continuous_attendance_last_frame_number = 0
                        st.rerun()

        stream = st.session_state.continuous_attendance_stream
        if stream is not None:
            st.success("Continuous attendance monitoring is running.")
            preview_placeholder = st.empty()
            status_placeholder = st.empty()

            @st.fragment(run_every=0.15)
            def monitor_continuous_attendance():
                frame, frame_time, frame_number = stream.read_latest()
                if stream.error:
                    status_placeholder.error(stream.error)
                    return

                if frame is None:
                    status_placeholder.warning("Waiting for camera frames...")
                    return

                if frame_time is not None and time.monotonic() - frame_time > 2:
                    status_placeholder.warning(
                        "Waiting for fresh live camera frames..."
                    )
                    return

                if (
                    frame_number
                    == st.session_state.continuous_attendance_last_frame_number
                ):
                    status_placeholder.info(
                        "Waiting for the next live camera frame..."
                    )
                    return
                st.session_state.continuous_attendance_last_frame_number = (
                    frame_number
                )

                face_count, preview_frame = detect_faces_in_frame(frame)
                success, encoded = cv2.imencode(
                    ".jpg",
                    preview_frame,
                    [cv2.IMWRITE_JPEG_QUALITY, 90],
                )
                if not success:
                    status_placeholder.error(
                        "Could not render the current camera frame."
                    )
                    return

                preview_placeholder.image(
                    encoded.tobytes(),
                    alt="Continuous live attendance camera preview",
                    width="stretch",
                )

                if face_count > 0:
                    confirmations = (
                        st.session_state.continuous_attendance_confirmations + 1
                    )
                    st.session_state.continuous_attendance_confirmations = confirmations

                    if (
                        confirmations >= 3
                        and not st.session_state.continuous_attendance_marked
                    ):
                        marked, already_recorded, message = record_class_attendance(
                            selected_class
                        )
                        st.session_state.continuous_attendance_marked = True
                        if marked:
                            st.session_state.continuous_attendance_message = message
                        elif already_recorded:
                            st.session_state.continuous_attendance_message = (
                                f"Class {selected_class} already has today's "
                                "attendance records."
                            )
                        else:
                            st.session_state.continuous_attendance_message = message
                else:
                    st.session_state.continuous_attendance_confirmations = 0

                message = st.session_state.continuous_attendance_message
                if message:
                    status_placeholder.success(message)
                elif face_count > 0:
                    status_placeholder.info(
                        "Face detected. Confirming continuously..."
                    )
                else:
                    status_placeholder.warning(
                        "Monitoring continuously; no face detected."
                    )

            monitor_continuous_attendance()

    if video_source == "Upload a video":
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
                    if detection is None:
                        st.error("The video check is missing. Upload a video.")
                    elif detection.frames_with_faces == 0:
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
    st.subheader("Manual status")
    st.caption("Use manual status for Absent, Late, Leave, or Sick.")

    with st.form("manual_attendance_status"):
        selected_student_id = st.selectbox(
            "Student",
            options=student_ids,
            format_func=lambda student_id: next(
                f"{student.student_code} - {student.full_name}"
                for student in students
                if student.id == student_id
            ),
        )
        selected_status = st.selectbox(
            "Status",
            options=["Present", "Absent", "Late", "Leave", "Sick"],
        )
        mark_status = st.form_submit_button(
            f"Mark {selected_status}",
            type="primary",
            width="stretch",
        )

    if mark_status:
        recorded, message = record_attendance(
            selected_student_id,
            selected_status,
        )
        if recorded:
            st.success(message)
        else:
            st.warning(message)

    st.divider()
    st.subheader("Mark a whole class")

    class_names = sorted(
        {
            student.class_name
            for student in students
            if student.class_name.strip()
        }
    )
    if class_names:
        selected_bulk_class = st.selectbox(
            "Class",
            options=class_names,
            key="bulk_attendance_class",
        )
        selected_bulk_status = st.selectbox(
            "Class status",
            options=["Absent", "Late", "Leave", "Sick"],
            key="bulk_attendance_status",
        )

        if st.button(
            f"Mark unrecorded students in {selected_bulk_class} {selected_bulk_status}",
            width="stretch",
        ):
            marked, already_recorded, message = record_class_attendance(
                selected_bulk_class,
                selected_bulk_status,
            )
            if marked:
                st.success(message)
            elif already_recorded:
                st.info(
                    f"All registered students in class {selected_bulk_class} "
                    "already have attendance for today."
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

    table = []
    record_options = []

    for attendance, student in records:
        table.append({
            "Student ID": student.student_code,
            "Name": student.full_name,
            "Class": student.class_name,
            "Status": attendance.status,
            "Time": attendance.attendance_time.strftime("%I:%M:%S %p"),
        })
        record_options.append(
            (
                attendance.id,
                f"{student.student_code} - {student.full_name}",
                attendance.status,
            )
        )

    st.dataframe(
        pd.DataFrame(table),
        hide_index=True,
        alt=f"Attendance records for {selected_date.isoformat()}",
    )

    st.divider()
    st.subheader("Edit or delete attendance")

    selected_record = st.selectbox(
        "Attendance record",
        options=record_options,
        format_func=lambda record: (
            f"{record[1]} - {record[2]} "
            f"(record {record[0]})"
        ),
        key=f"attendance_record_{selected_date.isoformat()}",
    )
    attendance_id = selected_record[0]

    col1, col2 = st.columns(2)
    with col1:
        new_status = st.selectbox(
            "New status",
            options=["Present", "Absent", "Late", "Leave", "Sick"],
            index=["Present", "Absent", "Late", "Leave", "Sick"].index(
                selected_record[2]
            ),
            key=f"new_status_{selected_date.isoformat()}_{attendance_id}",
        )
        if st.button(
            "Update status",
            width="stretch",
            key=f"update_status_{selected_date.isoformat()}_{attendance_id}",
        ):
            updated, message = update_attendance_status(
                attendance_id,
                new_status,
            )
            if updated:
                st.success(message)
                st.rerun()
            else:
                st.warning(message)

    with col2:
        st.write("Delete this record")
        confirm_delete = st.checkbox(
            "Confirm deletion",
            key=f"confirm_delete_{selected_date.isoformat()}_{attendance_id}",
        )
        if st.button(
            "Delete attendance",
            type="secondary",
            width="stretch",
            disabled=not confirm_delete,
            key=f"delete_status_{selected_date.isoformat()}_{attendance_id}",
        ):
            deleted, message = delete_attendance(attendance_id)
            if deleted:
                st.success(message)
                st.rerun()
            else:
                st.warning(message)
