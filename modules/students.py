
import streamlit as st
import pandas as pd
import qrcode
from io import BytesIO
from sqlalchemy.exc import IntegrityError

from database.connection import SessionLocal
from database.models import Student


def render_students_page():
    st.title("Student Management")
    st.caption("Register, manage, search, and generate student QR codes.")

    db = SessionLocal()

    try:
        # Registration form
        st.subheader("Register New Student")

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

            submitted = st.form_submit_button(
                "Register Student",
                use_container_width=True
            )

            if submitted:
                if not student_code.strip() or not full_name.strip() or not class_name.strip():
                    st.error("Student ID, Full Name, and Class are required.")
                else:
                    new_student = Student(
                        student_code=student_code.strip(),
                        full_name=full_name.strip(),
                        class_name=class_name.strip(),
                        section=section.strip() or None,
                        roll_number=roll_number.strip() or None,
                        guardian_name=guardian_name.strip() or None,
                        guardian_phone=guardian_phone.strip() or None,
                        qr_code=student_code.strip()
                    )

                    try:
                        db.add(new_student)
                        db.commit()
                        st.success("Student registered successfully!")
                     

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
                use_container_width=True,
                hide_index=True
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
                        

                if st.button("Delete Selected Student", type="secondary"):
                    db.delete(selected_student)
                    db.commit()
                    st.success("Student deleted successfully!")
                 

                st.divider()

                # QR code generation
                st.subheader("Student QR Code")

                qr = qrcode.make(
                    f"STUDENT:{selected_student.student_code}"
                )

                qr_buffer = BytesIO()
                qr.save(qr_buffer, format="PNG")
                qr_bytes = qr_buffer.getvalue()

                st.image(qr_bytes, width=220)

                st.download_button(
                    "Download Student QR Code",
                    data=qr_bytes,
                    file_name=f"{selected_student.student_code}_QR.png",
                    mime="image/png"
                )

        else:
            st.info("Register a student first to edit records or generate QR codes.")

    finally:
        db.close()
