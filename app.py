from datetime import date

from dotenv import load_dotenv

import pandas as pd
import streamlit as st

load_dotenv()

from database.connection import Base, SessionLocal, engine
from database.models import Attendance, Student
from modules.authentication import (
    clear_authenticated_session,
    render_auth_gate,
)
from modules.students import render_students_page
from modules.camera import render_camera_page
from modules.attendance import (
    render_attendance_history_page,
    render_attendance_page,
)
from modules.reports import render_reports_page
from modules.settings import render_settings_page
from services.face_enrollment_storage import (
    PERSISTENT_STORAGE_MODE,
    get_face_storage_mode,
    load_persistent_templates,
    validate_storage_configuration,
)

Base.metadata.create_all(bind=engine)

# Page configuration
st.set_page_config(
    page_title="Smart School Attendance",
    page_icon="🎓",
    layout="wide"
)

# Custom styling
st.markdown("""
<style>
.main {
    background-color: #f5f7fb;
}
h1 {
    color: #183153;
}
</style>
""", unsafe_allow_html=True)

try:
    validate_storage_configuration()
except RuntimeError as error:
    st.error(str(error))
    st.stop()

current_user = render_auth_gate()
if current_user is None:
    st.stop()

st.session_state["current_user_id"] = current_user.id
st.session_state["current_user_role"] = current_user.role
storage_mode = get_face_storage_mode()
if st.session_state.get("face_storage_mode") != storage_mode:
    st.session_state.pop("student_face_templates", None)
    st.session_state["face_storage_mode"] = storage_mode

if storage_mode == PERSISTENT_STORAGE_MODE:
    db = SessionLocal()
    try:
        st.session_state["student_face_templates"] = load_persistent_templates(db)
    except RuntimeError as error:
        st.error(str(error))
        st.stop()
    finally:
        db.close()
else:
    st.session_state.setdefault("student_face_templates", {})

# Sidebar
st.sidebar.title("🎓 Smart Attendance")
st.sidebar.caption("AI-Based School Management")
st.sidebar.caption(f"{current_user.username} ({current_user.role})")

if st.sidebar.button("Logout", width="stretch"):
    clear_authenticated_session()
    st.rerun()

available_pages = [
    "Dashboard",
    "Camera Monitoring",
    "Attendance",
    "Attendance History",
    "Reports",
]
if current_user.role == "admin":
    available_pages.insert(1, "Students")
    available_pages.append("Settings")

page = st.sidebar.radio(
    "Navigation",
    available_pages,
)

# Dashboard
if page == "Dashboard":

    st.title("Smart School Attendance Dashboard")
    st.caption("Computer Vision Based Attendance Management")

    st.write("Welcome to the Smart School Attendance System.")

    db = SessionLocal()
    try:
        total_students = db.query(Student).count()
        present_today = db.query(Attendance).filter_by(
            attendance_date=date.today(),
            status="Present",
        ).count()
        absent_today = db.query(Attendance).filter_by(
            attendance_date=date.today(),
            status="Absent",
        ).count()
        unmarked_today = max(total_students - db.query(Attendance).filter(
            Attendance.attendance_date == date.today()
        ).count(), 0)
        today_records = (
            db.query(Attendance, Student)
            .join(Student, Attendance.student_id == Student.id)
            .filter(Attendance.attendance_date == date.today())
            .order_by(Attendance.attendance_time.desc())
            .all()
        )
    finally:
        db.close()

    attendance_rate = (
        present_today / total_students * 100 if total_students else 0
    )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Total Students", total_students)
    col2.metric("Present Today", present_today)
    col3.metric("Absent Today", absent_today)
    col4.metric("Not Marked", unmarked_today)

    st.divider()

    st.subheader("Today's Attendance")

    if today_records:
        data = pd.DataFrame([
            {
                "Student ID": student.student_code,
                "Student Name": student.full_name,
                "Class": student.class_name,
                "Status": attendance.status,
                "Time": attendance.attendance_time.strftime("%I:%M:%S %p"),
            }
            for attendance, student in today_records
        ])
        st.dataframe(
            data,
            hide_index=True,
            alt="Today's recorded student attendance",
        )
    else:
        st.info("No attendance has been recorded today.")

        st.divider()
        st.subheader("Recent attendance activity")
        db = SessionLocal()
        try:
            recent_records = (
                db.query(Attendance, Student)
                .join(Student, Attendance.student_id == Student.id)
                .order_by(
                    Attendance.attendance_date.desc(),
                    Attendance.attendance_time.desc(),
                )
                .limit(10)
                .all()
            )
        finally:
            db.close()
        if recent_records:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Student ID": student.student_code,
                            "Student Name": student.full_name,
                            "Class": student.class_name,
                            "Date": attendance.attendance_date.isoformat(),
                            "Status": attendance.status,
                            "Time": attendance.attendance_time.strftime("%I:%M:%S %p"),
                        }
                        for attendance, student in recent_records
                    ]
                ),
                hide_index=True,
            )
        else:
            st.info("There is no recent attendance activity.")

elif page == "Students":
    render_students_page()

elif page == "Camera Monitoring":
    render_camera_page()

elif page == "Attendance":
    render_attendance_page()

elif page == "Attendance History":
    render_attendance_history_page()

elif page == "Reports":
    render_reports_page()

elif page == "Settings":
    if current_user.role != "admin":
        st.error("Administrator access is required.")
        st.stop()
    render_settings_page(current_user.id)
