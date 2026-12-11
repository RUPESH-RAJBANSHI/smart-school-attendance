# 🎓 Smart AI-Based School Attendance Management System

A Python-based school attendance management system using Streamlit, SQLite, QR codes, and computer vision technologies.

This project is being developed as a school exhibition prototype to demonstrate how technology can simplify student attendance management.

## 🚀 Project Overview

The Smart AI-Based School Attendance Management System aims to provide a digital solution for managing student records and attendance.

The system combines a user-friendly web interface, database management, QR code technology, and computer vision demonstrations.

## ✨ Current Features

- Student registration
- Student information management
- Student search
- Edit student information
- Delete student records
- SQLite database integration
- Student QR code generation
- QR code download
- Dashboard with sample attendance statistics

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
| QRCode | QR code generation |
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
│   └── students.py
│
├── services/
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
- [x] QR code generation
- [ ] QR code scanning
- [ ] Android mobile camera integration
- [ ] OpenCV-based non-identifying face detection
- [ ] Attendance recording
- [ ] Attendance history
- [ ] Attendance reports
- [ ] Dashboard analytics
- [ ] Final testing and exhibition preparation

## 🔐 Privacy and Demonstration

This project is an educational prototype.

- Use fictional student records for demonstrations.
- QR codes are used for student attendance verification.
- Computer vision demonstrations are designed without identifying students by their faces.
- Avoid collecting or storing children's facial biometric information.

## 🎯 Project Goal

To demonstrate how Python, QR codes, databases, and computer vision can contribute to a modern and efficient school attendance management system.

## 👨‍💻 Developer

**Rupesh Rajbanshi**

GitHub: https://github.com/Rupesh-Rajbanshi

---

*Developed as an educational and school exhibition project.*
