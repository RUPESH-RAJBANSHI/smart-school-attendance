import streamlit as st
import pandas as pd
from datetime import date
from database.connection import SessionLocal
from database.models import Attendance, Student
from modules.students import render_students_page
from modules.camera import render_camera_page
from modules.attendance import (
    render_attendance_history_page,
    render_attendance_page,
)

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

# Sidebar
st.sidebar.title("🎓 Smart Attendance")
st.sidebar.caption("AI-Based School Management")


page = st.sidebar.radio(
    "Navigation",
    [
        "Dashboard",
        "Students",
        "Camera Monitoring",
        "Attendance",
        "Attendance History",
        "Reports",
        "Settings"
    ]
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

elif page == "Students":
    render_students_page()

elif page == "Camera Monitoring":
    render_camera_page()

elif page == "Attendance":
    render_attendance_page()

elif page == "Attendance History":
    render_attendance_history_page()

elif page == "Reports":
    st.title("Attendance Reports")
    st.info("Reports module is coming soon.")

elif page == "Settings":
    st.title("System Settings")
    st.info("System settings will be developed later.")
