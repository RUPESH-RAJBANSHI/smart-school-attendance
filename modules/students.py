
import streamlit as st
import pandas as pd
import cv2
import numpy as np
import time
from sqlalchemy.exc import IntegrityError

from database.connection import SessionLocal
from database.models import Student
from modules.camera import CameraStream, build_camera_stream_url
from services.video_face_detection import (
    MIN_LIVE_FACE_FRAMES,
    detect_faces_in_frame,
    detect_faces_in_video,
    VideoFaceDetection,
)


def _clear_live_enrollment_detection():
    camera_stream = st.session_state.get("registration_camera_stream")
    if camera_stream is not None:
        camera_stream.stop()
    st.session_state.registration_camera_stream = None
    st.session_state.registration_frame_bytes = None
    st.session_state.registration_face_streak = 0
    st.session_state.registration_last_frame_number = 0
    st.session_state.live_enrollment_detection = None


def render_students_page():
    st.title("Student Management")
    st.caption("Register students using a short video, then manage their records.")

    db = SessionLocal()

    try:
        st.subheader("Register a student")
        st.session_state.setdefault("live_enrollment_detection", None)
        st.session_state.setdefault("registration_camera_stream", None)
        st.session_state.setdefault("registration_frame_bytes", None)
        st.session_state.setdefault("registration_face_streak", 0)
        st.session_state.setdefault("registration_last_frame_number", 0)
        video_source = st.segmented_control(
            "Enrollment video source",
            ["Upload a video", "Take live video"],
            default="Take live video",
            key="student_enrollment_video_source",
            on_change=_clear_live_enrollment_detection,
            required=True,
        )

        live_detection = st.session_state.live_enrollment_detection
        if video_source == "Take live video":
            st.info(
                "Live registration uses continuous face detection to capture "
                "one registration frame. It does not identify anyone or save "
                "videos or facial data."
            )
            camera_url = st.text_input(
                "Android camera address",
                placeholder="http://192.168.1.3:8080",
                key="registration_camera_url",
            )

            camera_col, stop_col = st.columns(2)
            with camera_col:
                start_camera = st.button(
                    "Start continuous live video",
                    key="start_live_enrollment",
                    width="stretch",
                )
            with stop_col:
                stop_camera = st.button(
                    "Stop live video",
                    key="stop_live_enrollment",
                    width="stretch",
                )

            if stop_camera:
                _clear_live_enrollment_detection()
                st.rerun()

            if start_camera:
                if not camera_url.strip():
                    st.error("Enter your Android camera address.")
                else:
                    try:
                        stream_url = build_camera_stream_url(camera_url)
                        existing_stream = st.session_state.registration_camera_stream
                        if existing_stream is not None:
                            existing_stream.stop()
                        st.session_state.registration_camera_stream = None

                        camera = CameraStream(stream_url)
                        if camera.error:
                            st.error(camera.error)
                        else:
                            st.session_state.registration_camera_stream = camera
                            st.session_state.registration_frame_bytes = None
                            st.session_state.registration_face_streak = 0
                            st.session_state.registration_last_frame_number = 0
                            st.session_state.live_enrollment_detection = None
                            st.rerun()
                    except ValueError as error:
                        st.error(str(error))

            camera = st.session_state.registration_camera_stream
            if camera is not None:
                preview_placeholder = st.empty()
                status_placeholder = st.empty()

                @st.fragment(run_every=0.15)
                def show_registration_camera():
                    frame, frame_time, frame_number = camera.read_latest()
                    if camera.error:
                        status_placeholder.error(camera.error)
                        return

                    if frame is None:
                        status_placeholder.warning(
                            "Waiting for live camera frames..."
                        )
                        return

                    if (
                        frame_time is not None
                        and time.monotonic() - frame_time > 2
                    ):
                        status_placeholder.warning(
                            "Waiting for fresh live camera frames..."
                        )
                        return

                    last_processed_frame = st.session_state.get(
                        "registration_last_frame_number",
                        0,
                    )
                    if frame_number == last_processed_frame:
                        status_placeholder.info(
                            "Waiting for the next live camera frame..."
                        )
                        return
                    st.session_state.registration_last_frame_number = frame_number

                    face_count, preview_frame = detect_faces_in_frame(frame)

                    if face_count == 1:
                        st.session_state.registration_face_streak += 1
                        status_placeholder.success(
                            "Face detected. Capturing when position is stable..."
                        )
                    else:
                        st.session_state.registration_face_streak = 0
                        status_placeholder.info(
                            "Waiting for exactly one clear face..."
                        )

                    success, preview = cv2.imencode(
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
                        preview.tobytes(),
                        alt="Live student registration preview",
                        width="stretch",
                    )

                    if (
                        st.session_state.registration_face_streak
                        >= MIN_LIVE_FACE_FRAMES
                        and st.session_state.registration_frame_bytes is None
                    ):
                        success, encoded = cv2.imencode(
                            ".jpg",
                            frame,
                            [cv2.IMWRITE_JPEG_QUALITY, 95],
                        )
                        if success:
                            st.session_state.registration_frame_bytes = (
                                encoded.tobytes()
                            )
                            st.session_state.live_enrollment_detection = (
                                VideoFaceDetection(
                                    frames_checked=MIN_LIVE_FACE_FRAMES,
                                    frames_with_faces=MIN_LIVE_FACE_FRAMES,
                                    max_faces=1,
                                )
                            )
                            camera.stop()
                            st.session_state.registration_camera_stream = None
                            status_placeholder.success(
                                "Registration frame captured. Live video stopped."
                            )
                            st.rerun()
                        else:
                            status_placeholder.error(
                                "Could not capture the registration frame. "
                                "Keep the camera running and try again."
                            )

                show_registration_camera()

            if st.session_state.registration_frame_bytes is not None:
                st.image(
                    st.session_state.registration_frame_bytes,
                    caption="Captured registration frame",
                    alt="Captured student face for registration",
                    width="stretch",
                )
                st.success("Registration frame captured; ready to register.")

        st.subheader("Student details")
        with st.form("student_registration"):
            col1, col2 = st.columns(2)

            with col1:
                student_code = st.text_input("Student ID *")
                full_name = st.text_input("Full Name *")
                class_name = st.text_input("Class *")
                section = st.text_input("Section")

            with col2:
                roll_number = st.text_input("Roll Number")
                guardian_name = st.text_input("Guardian Name")
                guardian_phone = st.text_input("Guardian Phone")

            enrollment_video = None
            if video_source == "Upload a video":
                enrollment_video = st.file_uploader(
                    "Student enrollment video",
                    type=["mp4", "mov", "avi", "mkv", "webm"],
                    max_upload_size=25,
                    help=(
                        "Record a clear video up to 20 seconds long. "
                        "It is not saved as part of the student record."
                    ),
                )
            else:
                st.caption(
                    "Registration will use only the captured face frame."
                )

            video_permission = st.checkbox(
                "I have permission to process this student's video.",
            )
            student_confirmed = st.checkbox(
                "I confirmed the video shows the student named above.",
            )

            submitted = st.form_submit_button(
                (
                    "Register student after live video check"
                    if video_source == "Take live video"
                    else "Check video and register"
                ),
                width="stretch",
                disabled=(
                    video_source == "Take live video"
                    and (
                        st.session_state.registration_frame_bytes is None
                        or live_detection is None
                    )
                ),
            )

            if submitted:
                if video_source not in ("Upload a video", "Take live video"):
                    st.error("Choose a video source before registering.")
                elif (
                    not student_code.strip()
                    or not full_name.strip()
                    or not class_name.strip()
                ):
                    st.error("Student ID, Full Name, and Class are required.")
                elif video_source == "Upload a video" and enrollment_video is None:
                    st.error("Upload a short student video to continue.")
                elif video_source == "Take live video" and live_detection is None:
                    st.error("Record a live video before registering this student.")
                elif not video_permission:
                    st.error("Confirm permission before processing the video.")
                elif not student_confirmed:
                    st.error("Confirm that the video shows this student.")
                else:
                    existing_student = db.query(Student.id).filter_by(
                        student_code=student_code.strip()
                    ).first()

                    if existing_student:
                        st.error("This Student ID already exists.")
                    else:
                        try:
                            if video_source == "Upload a video":
                                detection = detect_faces_in_video(
                                    enrollment_video.getvalue(),
                                    enrollment_video.name,
                                )
                            else:
                                frame_bytes = (
                                    st.session_state.registration_frame_bytes
                                )
                                if frame_bytes is None:
                                    raise ValueError(
                                        "No registration frame has been captured."
                                    )
                                captured_frame = cv2.imdecode(
                                    np.frombuffer(frame_bytes, dtype=np.uint8),
                                    cv2.IMREAD_COLOR,
                                )
                                if captured_frame is None:
                                    raise ValueError(
                                        "The captured registration frame could not be read."
                                    )
                                face_count, _ = detect_faces_in_frame(
                                    captured_frame
                                )
                                if face_count != 1:
                                    raise ValueError(
                                        "Capture a new frame with exactly one clear face."
                                    )
                                detection = VideoFaceDetection(
                                    frames_checked=1,
                                    frames_with_faces=1,
                                    max_faces=1,
                                )
                        except ValueError as error:
                            st.error(str(error))
                        else:
                            if detection is None:
                                st.error(
                                    "The video check is missing. Upload or record a video."
                                )
                            elif (
                                video_source == "Take live video"
                                and (
                                    detection.frames_with_faces == 0
                                    or detection.max_faces != 1
                                )
                            ):
                                st.error(
                                    "The captured frame needs exactly one clear face."
                                )
                            elif (
                                video_source == "Upload a video"
                                and detection.frames_with_faces == 0
                            ):
                                st.error(
                                    "No face was detected. Upload a clear video "
                                    "and try again."
                                )
                            else:
                                new_student = Student(
                                    student_code=student_code.strip(),
                                    full_name=full_name.strip(),
                                    class_name=class_name.strip(),
                                    section=section.strip() or None,
                                    roll_number=roll_number.strip() or None,
                                    guardian_name=guardian_name.strip() or None,
                                    guardian_phone=guardian_phone.strip() or None,
                                )

                                try:
                                    db.add(new_student)
                                    db.commit()
                                    st.session_state.live_enrollment_detection = None
                                    st.session_state.registration_frame_bytes = None
                                    st.session_state.registration_face_streak = 0
                                    st.session_state.registration_last_frame_number = 0
                                    st.success(
                                        "Student registered after a face-presence check."
                                    )
                                    st.caption(
                                        "A registration frame was captured and checked. "
                                        "The frame was not added to the student record, "
                                        "and no facial data was retained."
                                    )
                                except IntegrityError:
                                    db.rollback()
                                    st.error("This Student ID already exists.")

        st.divider()

        # Fetch students
        students = db.query(Student).order_by(Student.id.desc()).all()

        st.subheader("Registered Students")
        st.metric("Total Registered Students", len(students))

        search = st.text_input(
            "Search by Student ID or Name",
            placeholder="Enter student ID or name..."
        )

        filtered_students = [
            student for student in students
            if search.lower() in student.student_code.lower()
            or search.lower() in student.full_name.lower()
        ]

        if filtered_students:
            student_data = []

            for student in filtered_students:
                student_data.append({
                    "Student ID": student.student_code,
                    "Name": student.full_name,
                    "Class": student.class_name,
                    "Section": student.section or "-",
                    "Roll Number": student.roll_number or "-"
                })

            st.dataframe(
                pd.DataFrame(student_data),
                hide_index=True,
                alt="Registered students and their class information",
            )
        else:
            st.info("No students found.")

        st.divider()

        # Edit student
        st.subheader("Edit Student Information")

        if students:
            selected_id = st.selectbox(
                "Select Student",
                options=[student.id for student in students],
                format_func=lambda student_id: next(
                    s.student_code + " - " + s.full_name
                    for s in students if s.id == student_id
                )
            )

            selected_student = db.query(Student).filter_by(
                id=selected_id
            ).first()

            if selected_student:
                with st.form("edit_student"):
                    edit_name = st.text_input(
                        "Full Name",
                        value=selected_student.full_name
                    )
                    edit_class = st.text_input(
                        "Class",
                        value=selected_student.class_name
                    )
                    edit_section = st.text_input(
                        "Section",
                        value=selected_student.section or ""
                    )
                    edit_roll = st.text_input(
                        "Roll Number",
                        value=selected_student.roll_number or ""
                    )
                    edit_guardian = st.text_input(
                        "Guardian Name",
                        value=selected_student.guardian_name or ""
                    )
                    edit_phone = st.text_input(
                        "Guardian Phone",
                        value=selected_student.guardian_phone or ""
                    )

                    update = st.form_submit_button("Update Student")

                    if update:
                        if not edit_name.strip() or not edit_class.strip():
                            st.error("Name and Class are required.")
                        else:
                            selected_student.full_name = edit_name.strip()
                            selected_student.class_name = edit_class.strip()
                            selected_student.section = edit_section.strip() or None
                            selected_student.roll_number = edit_roll.strip() or None
                            selected_student.guardian_name = edit_guardian.strip() or None
                            selected_student.guardian_phone = edit_phone.strip() or None

                            db.commit()
                            st.success("Student updated successfully!")
                        

                st.caption(
                    "Deleting a student also deletes that student's attendance history."
                )
                if st.button("Delete Selected Student", type="secondary"):
                    db.delete(selected_student)
                    db.commit()
                    st.success("Student deleted successfully!")
                 

                st.divider()

        else:
            st.info("Register a student first to edit student information.")

    finally:
        db.close()
