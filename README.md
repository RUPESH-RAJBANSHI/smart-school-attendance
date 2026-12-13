# 🎓 Smart AI-Based School Attendance Management System

A Python-based school attendance management system using Streamlit, SQLite, and non-identifying computer vision.

This project is being developed as a school exhibition prototype to demonstrate how technology can simplify student attendance management.

## 🚀 Project Overview

The Smart AI-Based School Attendance Management System aims to provide a digital solution for managing student records and attendance.

The system combines a user-friendly web interface, database management, and face-presence detection for staff-confirmed attendance.

## ✨ Current Features

- Student registration
- Student information management
- Student search
- Edit student information
- Delete student records
- SQLite database integration
- Uploaded or live Android video enrollment with face-presence checks
- Live Android-camera attendance that marks a selected class present when any face is detected
- Uploaded-video attendance with staff identity confirmation
- Daily attendance records and history
- Dashboard statistics from the attendance database

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python 3.12 | Main programming language |
| Streamlit | Web application interface |
| SQLite | Database |
| SQLAlchemy | Database management |
| OpenCV | Computer vision |
| NumPy | Image processing |
| Pandas | Data management |
| Plotly | Data visualization |
| Pillow | Image processing |

## 📁 Project Structure

```text
smart-school-attendance/
│
├── app.py
├── requirements.txt
├── README.md
├── .gitignore
│
├── assets/
│
├── data/
│   └── school_attendance.db
│
├── database/
│   ├── __init__.py
│   ├── connection.py
│   ├── models.py
│   └── init_db.py
│
├── modules/
│   ├── __init__.py
│   ├── attendance.py
│   ├── camera.py
│   └── students.py
│
├── services/
│   └── video_face_detection.py
│
└── venv/
```

## ⚙️ Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/YOUR-USERNAME/smart-school-attendance.git
```

### 2. Navigate to the project directory

```bash
cd smart-school-attendance
```

### 3. Create a virtual environment

```bash
python -m venv venv
```

### 4. Activate the virtual environment

Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

### 5. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 6. Initialize the database

```bash
python -m database.init_db
```

### 7. Run the application

```bash
streamlit run app.py
```

Open the application in your browser:

http://localhost:8501

## 🗺️ Development Roadmap

- [x] Initial dashboard
- [x] Project environment setup
- [x] SQLite database configuration
- [x] Student database model
- [x] Student registration
- [x] Student management
- [x] Android mobile camera integration
- [x] OpenCV-based non-identifying face detection
- [x] Uploaded and live Android video enrollment with non-identifying face detection
- [x] Staff-confirmed live-camera attendance recording
- [x] Attendance history
- [ ] Attendance reports
- [x] Dashboard analytics
- [ ] Final testing and exhibition preparation

## 🔐 Privacy and Demonstration

This project is an educational prototype.

- Use fictional student records for demonstrations.
- Short uploaded videos are checked only for visible face presence; they are not saved to the database.
- Staff must confirm which student is in an attendance video; face detection does not identify students.
- The app does not create or store facial templates or other facial biometric information.

## 🎯 Project Goal

To demonstrate how Python, databases, and non-identifying computer vision can contribute to school attendance management.

## 👨‍💻 Developer

**Rupesh Rajbanshi**

GitHub: https://github.com/Rupesh-Rajbanshi

---

*Developed as an educational and school exhibition project.*
