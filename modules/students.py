
import streamlit as st
import pandas as pd
import cv2
import numpy as np
import time
from sqlalchemy.exc import IntegrityError

from database.connection import SessionLocal
from database.models import Student
from modules.camera import (
    CAMERA_PROCESSING_INTERVAL_SECONDS,
    replace_camera_stream,
    should_refresh_camera_preview,
)
from services.video_face_detection import (
    MIN_LIVE_FACE_FRAMES,
    detect_faces_in_frame,
    detect_faces_in_video,
    VideoFaceDetection,
)
from services.face_recognition import (
    extract_face_template,
    extract_face_template_from_video,
)
from services.face_enrollment_storage import (
    PERSISTENT_STORAGE_MODE,
    create_enrollment,
    get_face_storage_mode,
)


def _cache_face_template(student_id, face_template):
    templates = st.session_state.student_face_templates
    current_templates = templates.get(student_id, [])
    if current_templates and isinstance(current_templates[0], (int, float)):
        current_templates = [current_templates]
    templates[student_id] = current_templates + [face_template.tolist()]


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
    storage_mode = get_face_storage_mode()
    if storage_mode == PERSISTENT_STORAGE_MODE:
        st.caption(
            "Register students and store authorized face templates encrypted "
            "in the local database."
        )
    else:
        st.caption(
            "Register students and enroll face templates for matching during "
            "this browser session."
        )

    db = SessionLocal()

    try:
        st.session_state.setdefault("student_face_templates", {})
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
            if storage_mode == PERSISTENT_STORAGE_MODE:
                st.info(
                    "Live registration creates an encrypted persistent face "
                    "template. Raw camera frames are not saved to the database."
                )
            else:
                st.info(
                    "Live registration creates a face template for matching. "
                    "Templates are kept only in this browser session."
                )
            camera_source = st.selectbox(
                "Camera source",
                ["PC webcam", "Android IP camera"],
                key="registration_camera_source",
            )
            camera_url = ""
            if camera_source == "Android IP camera":
                camera_url = st.text_input(
                    "Android camera address",
                    placeholder="http://192.168.1.3:8080",
                    key="registration_camera_url",
                )
                st.caption("Keep the phone and computer on the same Wi-Fi.")
            else:
                st.caption(
                    "Uses the default camera on the computer running this app. "
                    "For a remote deployment, this is the server's camera."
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

            if start_camera:
                existing_stream = st.session_state.registration_camera_stream
                try:
                    camera, camera_error = replace_camera_stream(
                        existing_stream,
                        camera_source,
                        camera_url,
                    )

                    if camera_error:
                        st.error(camera_error)
                    else:
                        st.session_state.registration_camera_stream = camera
                        st.session_state.registration_frame_bytes = None
                        st.session_state.registration_face_streak = 0
                        st.session_state.registration_last_frame_number = 0
                        st.session_state.live_enrollment_detection = None
                except ValueError as error:
                    st.error(str(error))

            camera = st.session_state.registration_camera_stream
            if camera is not None:
                preview_placeholder = st.empty()
                st.session_state["registration_preview_reserved"] = False
                last_preview_time = [None]

                @st.fragment(run_every=CAMERA_PROCESSING_INTERVAL_SECONDS)
                def show_registration_camera():
                    if not st.session_state.registration_preview_reserved:
                        preview_placeholder.empty()
                        st.session_state.registration_preview_reserved = True

                    status_placeholder = st.empty()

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

                    now = time.monotonic()
                    if (
                        last_preview_time[0] is None
                        or should_refresh_camera_preview(last_preview_time[0], now)
                    ):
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

                        last_preview_time[0] = now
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
                "I have school authorization and parent/guardian consent to use "
                "this student's face template.",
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
                                if detection.frames_with_faces == 0:
                                    raise ValueError(
                                        "No face was detected. Upload a clear video "
                                        "and try again."
                                    )
                                face_template = extract_face_template_from_video(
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
                                face_template = extract_face_template(
                                    captured_frame
                                )
                        except (RuntimeError, ValueError) as error:
                            st.error(str(error))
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
                                db.flush()
                                if (
                                    get_face_storage_mode()
                                    == PERSISTENT_STORAGE_MODE
                                ):
                                    create_enrollment(
                                        db,
                                        student_id=new_student.id,
                                        template=face_template,
                                        user_id=st.session_state["current_user_id"],
                                    )
                                db.commit()
                                _cache_face_template(
                                    new_student.id,
                                    face_template,
                                )
                                st.session_state.live_enrollment_detection = None
                                st.session_state.registration_frame_bytes = None
                                st.session_state.registration_face_streak = 0
                                st.session_state.registration_last_frame_number = 0
                                st.success(
                                    "Student registered and face template enrolled."
                                )
                                if (
                                    get_face_storage_mode()
                                    == PERSISTENT_STORAGE_MODE
                                ):
                                    st.caption(
                                        "The encrypted face template is stored in "
                                        "the local database. No face image was saved."
                                    )
                                else:
                                    st.caption(
                                        "The template is available only in this "
                                        "browser session. No face image or template "
                                        "was saved to the database."
                                    )
                            except IntegrityError:
                                db.rollback()
                                st.error("This Student ID already exists.")
                            except RuntimeError as error:
                                db.rollback()
                                st.error(str(error))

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

        if students:
            st.subheader("Enroll or refresh an existing student's face template")
            st.caption(
                "Enroll an additional template for this student. Upload a short "
                "video showing only the selected student."
            )
            with st.form("existing_face_enrollment"):
                face_student_id = st.selectbox(
                    "Student",
                    options=[student.id for student in students],
                    format_func=lambda student_id: next(
                        f"{student.student_code} - {student.full_name}"
                        for student in students
                        if student.id == student_id
                    ),
                )
                face_video = st.file_uploader(
                    "Face enrollment video",
                    type=["mp4", "mov", "avi", "mkv", "webm"],
                    max_upload_size=25,
                )
                face_permission = st.checkbox(
                    "I have school authorization and parent/guardian consent to "
                    "process and match this student's face."
                )
                face_identity_confirmed = st.checkbox(
                    "I verified that the selected student is the person in the video."
                )
                enroll_face = st.form_submit_button(
                    "Enroll face template",
                    type="primary",
                )

            if enroll_face:
                if face_video is None:
                    st.error("Upload a short face enrollment video.")
                elif not face_permission or not face_identity_confirmed:
                    st.error(
                        "Confirm permission and the student's identity before enrollment."
                    )
                else:
                    try:
                        face_template = extract_face_template_from_video(
                            face_video.getvalue(),
                            face_video.name,
                        )
                    except (RuntimeError, ValueError) as error:
                        st.error(str(error))
                    else:
                        if (
                            get_face_storage_mode()
                            == PERSISTENT_STORAGE_MODE
                        ):
                            try:
                                create_enrollment(
                                    db,
                                    student_id=face_student_id,
                                    template=face_template,
                                    user_id=st.session_state["current_user_id"],
                                )
                                db.commit()
                            except RuntimeError as error:
                                db.rollback()
                                st.error(str(error))
                            else:
                                _cache_face_template(
                                    face_student_id,
                                    face_template,
                                )
                                st.success(
                                    "Encrypted face enrollment stored. No face "
                                    "image was saved."
                                )
                        else:
                            _cache_face_template(
                                face_student_id,
                                face_template,
                            )
                            st.success(
                                "Face template enrolled for this browser session only."
                            )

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
                    st.session_state.student_face_templates.pop(
                        selected_student.id,
                        None,
                    )
                    st.success("Student deleted successfully!")
                 

                st.divider()

        else:
            st.info("Register a student first to edit student information.")

    finally:
        db.close()
