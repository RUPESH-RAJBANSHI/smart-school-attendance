from datetime import date, datetime
import time

import cv2
import pandas as pd
import streamlit as st
from sqlalchemy.exc import IntegrityError

from database.connection import SessionLocal
from database.models import Attendance, Student
from modules.camera import (
    CAMERA_PROCESSING_INTERVAL_SECONDS,
    CAMERA_PREVIEW_JPEG_QUALITY,
    replace_camera_stream,
    should_refresh_camera_preview,
)
from services.face_recognition import (
    detect_and_embed_faces,
    match_face_template,
)
from services.live_face_tracking import LiveFaceTracker
from services.video_face_detection import (
    detect_faces_in_video,
)

LIVE_ATTENDANCE_FACE_DURATION_SECONDS = 5
ATTENDANCE_TABLE_REFRESH_INTERVAL_SECONDS = 1.0


def _clear_live_attendance_detection():
    stream = st.session_state.get("continuous_attendance_stream")
    if stream is not None:
        stream.stop()
    st.session_state.continuous_attendance_stream = None
    st.session_state.continuous_attendance_last_frame_number = 0
    st.session_state.live_face_tracker = None
    st.session_state.live_attendance_results = {}


def record_attendance(
    student_id: int,
    status: str = "Present",
) -> tuple[bool, str]:
    allowed_statuses = {"Present", "Absent", "Late", "Leave", "Sick"}
    if status not in allowed_statuses:
        return False, "Invalid attendance status."

    db = SessionLocal()
    today = date.today()
    attendance_time = datetime.now().time().replace(microsecond=0)

    try:
        student = db.query(Student).filter_by(id=student_id).first()
        if student is None:
            return False, "The selected student no longer exists."

        existing = db.query(Attendance).filter_by(
            student_id=student.id,
            attendance_date=today,
        ).first()
        if existing:
            if status == "Present" and existing.status == "Absent":
                existing.status = status
                existing.attendance_time = attendance_time
                db.commit()
                return True, f"{student.full_name} marked present."
            if status == "Present" and existing.status == "Present":
                return True, f"{student.full_name} is already marked present today."
            return (
                False,
                f"{student.full_name} already has {existing.status.lower()} "
                "attendance for today.",
            )

        db.add(
            Attendance(
                student_id=student.id,
                attendance_date=today,
                attendance_time=attendance_time,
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
    st.caption(
        "Live camera mode matches a registered face and marks the student "
        "Present after each confident match stays visible for five seconds."
    )
    st.warning(
        "Face templates are session-only and are lost when this browser session "
        "ends. Unknown faces are not stored; verify consent and "
        "the match in your local testing before using attendance records."
    )

    db = SessionLocal()
    try:
        students = db.query(Student).order_by(Student.full_name).all()
    finally:
        db.close()

    st.session_state.setdefault("student_face_templates", {})
    student_ids = [student.id for student in students]
    students_by_id = {student.id: student for student in students}
    face_templates = {
        student_id: template
        for student_id, template in st.session_state.student_face_templates.items()
        if student_id in students_by_id
    }
    video_source = st.segmented_control(
        "Attendance video source",
        ["Live camera", "Upload a video"],
        default="Live camera",
        key="attendance_video_source",
        on_change=_clear_live_attendance_detection,
        required=True,
    )

    attendance_video = None

    if video_source == "Live camera":
        st.caption(
            f"Face profiles enrolled in this session: {len(face_templates)}."
        )
        if not face_templates:
            st.info(
                "Enroll students' face templates in Student Management in this "
                "same browser session before starting identity matching."
            )

        camera_source = st.selectbox(
            "Camera source",
            ["PC webcam", "Android IP camera"],
            key="attendance_camera_source",
        )
        camera_url = ""
        if camera_source == "Android IP camera":
            camera_url = st.text_input(
                "Android camera address",
                placeholder="http://192.168.1.3:8080",
                key="attendance_camera_url",
            )
            st.caption("Keep the phone and computer on the same Wi-Fi.")
        else:
            st.caption(
                "Uses the default camera on the computer running this app. "
                "For a remote deployment, this is the server's camera."
            )
        st.caption(
            "Keep one enrolled student in view for five seconds. A frame is "
            "captured when a face first appears."
        )

        st.session_state.setdefault("continuous_attendance_stream", None)
        st.session_state.setdefault("continuous_attendance_last_frame_number", 0)
        if st.session_state.get("live_face_tracker") is None:
            st.session_state.live_face_tracker = LiveFaceTracker(
                LIVE_ATTENDANCE_FACE_DURATION_SECONDS
            )
        st.session_state.setdefault("live_attendance_results", {})

        start_col, stop_col = st.columns(2)
        with start_col:
            start_continuous = st.button(
                "Start Face Detection",
                width="stretch",
                key="start_live_face_capture",
            )
        with stop_col:
            stop_continuous = st.button(
                "Stop Face Detection",
                width="stretch",
                key="stop_live_face_capture",
            )

        if stop_continuous:
            stream = st.session_state.continuous_attendance_stream
            if stream is not None:
                stream.stop()
            st.session_state.continuous_attendance_stream = None
            st.session_state.continuous_attendance_last_frame_number = 0
            st.session_state.live_face_tracker.reset()
            st.session_state.live_attendance_results = {}

        if start_continuous:
            old_stream = st.session_state.continuous_attendance_stream
            try:
                stream, camera_error = replace_camera_stream(
                    old_stream,
                    camera_source,
                    camera_url,
                )
            except ValueError as error:
                st.error(str(error))
            else:
                if camera_error:
                    st.error(camera_error)
                else:
                    st.session_state.continuous_attendance_stream = stream
                    st.session_state.continuous_attendance_last_frame_number = 0
                    st.session_state.live_face_tracker.reset()
                    st.session_state.live_attendance_results = {}

        stream = st.session_state.continuous_attendance_stream
        if stream is not None:
            st.success("Live face detection is running.")
            preview_placeholder = st.empty()
            st.session_state["attendance_preview_reserved"] = False
            last_preview_time = [None]

            @st.fragment(run_every=CAMERA_PROCESSING_INTERVAL_SECONDS)
            def monitor_continuous_attendance():
                if not st.session_state.attendance_preview_reserved:
                    preview_placeholder.empty()
                    st.session_state.attendance_preview_reserved = True

                status_placeholder = st.empty()

                frame, frame_time, frame_number = stream.read_latest()
                if stream.error:
                    st.session_state.live_face_tracker.reset()
                    status_placeholder.error(stream.error)
                    return

                if frame is None:
                    st.session_state.live_face_tracker.reset()
                    status_placeholder.warning("Waiting for camera frames...")
                    return

                if frame_time is not None and time.monotonic() - frame_time > 2:
                    st.session_state.live_face_tracker.reset()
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

                try:
                    detected_faces, preview_frame = detect_and_embed_faces(frame)
                    face_count = len(detected_faces)
                    current_matches = {}
                    face_results = []
                    for detected_face in detected_faces:
                        matched_student_id, match_score = (None, 0.0)
                        if face_templates:
                            matched_student_id, match_score = match_face_template(
                                detected_face.embedding,
                                face_templates,
                            )
                        student = students_by_id.get(matched_student_id)
                        if student is None:
                            matched_student_id = None
                            label = "UNKNOWN PERSON"
                            color = (0, 0, 255)
                        else:
                            current_matches[matched_student_id] = max(
                                match_score,
                                current_matches.get(matched_student_id, 0.0),
                            )
                            label = (
                                f"{student.full_name} ({student.student_code})"
                            )
                            color = (0, 255, 0)

                        x, y, box_width, box_height = detected_face.box
                        cv2.rectangle(
                            preview_frame,
                            (x, y),
                            (x + box_width, y + box_height),
                            color,
                            2,
                        )
                        cv2.putText(
                            preview_frame,
                            label,
                            (x, max(20, y - 10)),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.55,
                            color,
                            2,
                        )
                        face_results.append(
                            (matched_student_id, label, match_score)
                        )
                except (RuntimeError, ValueError) as error:
                    st.session_state.live_face_tracker.reset()
                    status_placeholder.error(str(error))
                    return

                now = time.monotonic()
                if (
                    last_preview_time[0] is None
                    or should_refresh_camera_preview(last_preview_time[0], now)
                ):
                    success, encoded = cv2.imencode(
                        ".jpg",
                        preview_frame,
                        [cv2.IMWRITE_JPEG_QUALITY, CAMERA_PREVIEW_JPEG_QUALITY],
                    )
                    if not success:
                        status_placeholder.error(
                            "Could not render the current camera frame."
                        )
                        return

                    last_preview_time[0] = now
                    preview_placeholder.image(
                        encoded.tobytes(),
                        alt="Live face detection camera preview",
                        width="stretch",
                    )

                durations, ready_student_ids = st.session_state.live_face_tracker.update(
                    set(current_matches),
                    time.monotonic(),
                )
                for student_id in ready_student_ids:
                    recorded, message = record_attendance(student_id)
                    st.session_state.live_attendance_results[student_id] = (
                        recorded,
                        message,
                    )
                    st.session_state.live_face_tracker.mark_completed(student_id)

                if face_count == 0:
                    status_placeholder.warning("No face detected.")
                else:
                    status_messages = []
                    for student_id, label, score in face_results:
                        if student_id is None:
                            status_messages.append(label)
                            continue
                        result = st.session_state.live_attendance_results.get(
                            student_id
                        )
                        if result is not None:
                            status_messages.append(result[1])
                        else:
                            seconds = min(
                                durations.get(student_id, 0.0),
                                LIVE_ATTENDANCE_FACE_DURATION_SECONDS,
                            )
                            status_messages.append(
                                f"{label} matched ({score:.3f}); "
                                f"{seconds:.1f}/"
                                f"{LIVE_ATTENDANCE_FACE_DURATION_SECONDS} seconds"
                            )
                    if not face_templates:
                        status_placeholder.info(
                            "No face templates are enrolled in this browser session."
                        )
                    else:
                        status_placeholder.markdown(
                            "\n\n".join(status_messages)
                        )

            monitor_continuous_attendance()

    if video_source == "Upload a video":
        if not students:
            st.info("Register a student before recording attendance.")
            return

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
    if not students:
        st.info("Register a student before recording attendance.")
        return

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

    @st.fragment(
        run_every=(
            ATTENDANCE_TABLE_REFRESH_INTERVAL_SECONDS
            if st.session_state.get("continuous_attendance_stream") is not None
            else None
        )
    )
    def render_today_attendance():
        st.subheader("Today's attendance")
        _render_attendance_records(date.today())

    render_today_attendance()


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

    if st.session_state.get("current_user_role") != "admin":
        return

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
