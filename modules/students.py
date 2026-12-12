
import streamlit as st
import pandas as pd
import cv2
from sqlalchemy.exc import IntegrityError

from database.connection import SessionLocal
from database.models import Student
from modules.camera import capture_live_camera_sample
from services.video_face_detection import detect_faces_in_video


def _clear_live_enrollment_detection():
    st.session_state.live_enrollment_detection = None


def render_students_page():
    st.title("Student Management")
    st.caption("Register students using a short video, then manage their records.")

    db = SessionLocal()

    try:
        st.subheader("Register a student")
        st.session_state.setdefault("live_enrollment_detection", None)
        video_source = st.segmented_control(
            "Enrollment video source",
            ["Upload a video", "Take live video"],
            default="Take live video",
            key="student_enrollment_video_source",
            on_change=_clear_live_enrollment_detection,
            required=True,
        )

        st.info(
            "Live registration uses the Android camera stream. Capture a short "
            "sample, enter the student's details, then register. Face detection "
            "does not identify anyone or save videos or facial data to the database."
        )

        live_detection = st.session_state.live_enrollment_detection
        if video_source == "Take live video":
            camera_url = st.text_input(
                "Android camera address",
                placeholder="http://192.168.1.3:8080",
                key="registration_camera_url",
            )
            st.caption(
                "Step 1: enter the Android camera's base address (the app adds "
                "/video). Step 2: take a five-second live sample. Then enter the "
                "student details below."
            )

            if st.button(
                "Take 5-second live video",
                key="record_live_enrollment",
                width="stretch",
            ):
                st.session_state.live_enrollment_detection = None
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
                            alt="Live student enrollment camera preview",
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
                        st.session_state.live_enrollment_detection = (
                            live_detection
                        )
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
                    "The live sample above will be checked when you register."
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
                            detection = (
                                detect_faces_in_video(
                                    enrollment_video.getvalue(),
                                    enrollment_video.name,
                                )
                                if video_source == "Upload a video"
                                else live_detection
                            )
                        except ValueError as error:
                            st.error(str(error))
                        else:
                            if detection is None:
                                st.error(
                                    "The video check is missing. Upload or record a video."
                                )
                            elif detection.frames_with_faces == 0:
                                st.error(
                                    "No face was detected. Upload or record a clear "
                                    "video and try again."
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
                                    st.success(
                                        "Student registered after a face-presence check."
                                    )
                                    st.caption(
                                        f"Checked {detection.frames_checked} video frames. "
                                        "The video was not added to the student record, "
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
