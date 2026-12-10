import streamlit as st
import pandas as pd
from datetime import datetime
from modules.students import render_students_page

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

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Total Students", "250")
    col2.metric("Present Today", "218")
    col3.metric("Absent Today", "32")
    col4.metric("Attendance Rate", "87.2%")

    st.divider()

    st.subheader("Today's Attendance")

    data = pd.DataFrame({
        "Student ID": ["STU001", "STU002", "STU003", "STU004"],
        "Student Name": [
            "Aarav Sharma",
            "Sita Rai",
            "Rohan Thapa",
            "Anisha Gurung"
        ],
        "Class": ["10", "9", "10", "8"],
        "Status": ["Present", "Present", "Absent", "Present"],
        "Time": ["09:05 AM", "09:08 AM", "-", "09:12 AM"]
    })

    st.dataframe(data, use_container_width=True)

    st.caption(
        "Demonstration data only. These are fictional student records."
    )

elif page == "Students":
    render_students_page()

elif page == "Camera Monitoring":
    st.title("Camera Monitoring")
    st.info("Camera integration will be developed in a later phase.")

elif page == "Attendance":
    st.title("Attendance Management")
    st.info("Attendance management module is coming soon.")

elif page == "Attendance History":
    st.title("Attendance History")
    st.info("Attendance history module is coming soon.")

elif page == "Reports":
    st.title("Attendance Reports")
    st.info("Reports module is coming soon.")

elif page == "Settings":
    st.title("System Settings")
    st.info("System settings will be developed later.")
