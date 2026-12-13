# 🎓 Smart AI-Based School Attendance Management System

A Python and Streamlit-based school attendance management system using SQLite, OpenCV, and computer vision.

This project was developed as a school exhibition prototype to demonstrate how computer vision and camera monitoring can support student attendance management.

The application integrates an Android mobile phone as an IP camera, allowing live video monitoring and non-identifying face detection.

---

## 📌 Project Overview

The Smart AI-Based School Attendance Management System provides a simple interface for managing student information, monitoring camera feeds, recording attendance, and viewing attendance statistics.

The system combines traditional attendance management with computer vision-based face-presence detection.

**Important:** Face detection identifies the presence of visible faces only. It does not recognize individual students or verify their identities.

---

## ✨ Features

### 1. Dashboard
- Total registered students
- Present students today
- Absent students today
- Students not yet marked
- Today's attendance table
- Attendance status and recording time

### 2. Student Management
- Register new students
- Search students by ID or name
- Edit student information
- Delete student records
- View registered students
- Required student ID, name, and class
- Optional section, roll number, guardian name, and guardian phone
- Uploaded-video and live-camera face-presence demonstrations

### 3. Attendance Management
- Automatic live-camera bulk attendance demonstration
- Continuous live-camera attendance monitoring
- Select a class and mark the whole class Present
- Non-identifying face-presence detection
- Prevent duplicate daily attendance records
- Manual attendance recording
- Individual student status selection
- Whole-class attendance status selection
- Uploaded-video attendance demonstration
- Staff confirmation for uploaded-video attendance
- Daily attendance history
- Attendance recording time and status

**Supported attendance statuses:**
- Present
- Absent
- Late
- Leave
- Sick

### 4. Camera Monitoring
- Android mobile camera integration
- Live MJPEG/FFmpeg video streaming
- OpenCV face-presence detection
- Multiple visible face detection
- Face detection statistics
- Camera resolution information
- Frame performance information
- Portrait and landscape camera support

---

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python 3.12 | Main programming language |
| Streamlit | Web application interface |
| SQLite | Local database |
| SQLAlchemy | Database operations |
| OpenCV 4.14.0 | Face-presence detection |
| NumPy | Image processing |
| Pandas | Data management and tables |
| Plotly | Data visualization |
| Pillow | Image processing |
| QR Code | Optional attendance support |
| Android IP Webcam | Live mobile camera streaming |
| VS Code | Development environment |

---

## 📂 Project Structure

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
│   ├── students.py
│   └── camera.py
│
├── services/
│
└── venv/
```

---

## ⚙️ Installation and Setup

### Prerequisites

Make sure you have installed:

- Python 3.12
- Visual Studio Code
- Git
- Android smartphone
- Android IP Webcam application

### 1. Clone the Repository

```bash
git clone https://github.com/RUPESH-RAJBANSHIa/smart-school-attendance.git
```

```bash
cd smart-school-attendance
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

### 3. Activate the Virtual Environment

For Windows Command Prompt:

```cmd
venv\Scripts\activate.bat
```

For Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

### 4. Install Dependencies

```bash
python -m pip install -r requirements.txt
```

### 5. Initialize the Database

```bash
python -m database.init_db
```

### 6. Run the Application

```bash
python -m streamlit run app.py
```

Open the application in your browser:

```text
http://localhost:8501
```

---

## 📱 Android Camera Setup

The application supports live camera streaming through an Android phone using an IP Webcam application.

Follow these steps:

1. Install an IP Webcam application on your Android phone.
2. Connect your phone and computer to the same Wi-Fi network.
3. Start the camera server on your phone.
4. Copy the IP address displayed by the application.
5. Open the Camera Monitoring page.
6. Enter the camera's base address.

Example:

```text
http://192.168.1.3:8080
```

The application automatically appends `/video` to the address.

The final video stream address becomes:

```text
http://192.168.1.3:8080/video
```

**Note:** Replace the example IP address with the address displayed by your phone.

---

## 👨‍🎓 How Student Registration Works

1. Open the Students page.
2. Select the student registration option.
3. Enter the student ID, full name, and class.
4. Provide optional student information.
5. Use the available video or camera demonstration if applicable.
6. Confirm the required permission.
7. Submit the registration form.

Uploaded videos are processed temporarily for non-identifying face-presence checks. The system does not create or store facial templates.

---

## 📸 How Live Bulk Attendance Works

The live-camera attendance demonstration uses face-presence detection to support a staff-supervised classroom attendance workflow.

Steps:

1. Open the Attendance page.
2. Select Live Camera.
3. Select the appropriate class.
4. Enter the Android camera address.
5. Capture the live-camera sample.
6. The system checks whether visible faces appear in the sampled frames.
7. If a face is detected, the application can mark the registered students in the selected class as Present.

**Important:** Face presence does not prove which students are present. The operator must independently verify the selected class and the attendance records before confirming them.

---

## 📝 Individual Attendance

### Uploaded Video Demonstration

1. Select Upload a Video.
2. Select a fictional student record.
3. Upload a short video.
4. Confirm permission to process the video.
5. Confirm that the selected student is visible.
6. Submit the attendance form.

The system checks for face presence. The selected student record is not matched against facial identity.

### Manual Attendance

Staff can select an individual student and assign an attendance status.

Available statuses:

- Present
- Absent
- Late
- Leave
- Sick

### Whole-Class Attendance

Staff can select a class and apply a status to students who do not already have an attendance record for the current date.

---

## 📊 Attendance Status Rules

| Status | Description |
|---|---|
| Present | Recorded through manual or supervised attendance workflows |
| Absent | Recorded through manual attendance |
| Late | Recorded through manual attendance |
| Leave | Recorded through manual attendance |
| Sick | Recorded through manual attendance |
| Not Marked | No attendance record exists for the selected date |

Students without attendance records are displayed as Not Marked. They are not automatically considered Absent.

---

## 🗄️ Database Structure

The application uses SQLite for local data storage and SQLAlchemy for database operations.

**Database location:**

```text
data/school_attendance.db
```

### Students Table

| Field | Description |
|---|---|
| id | Primary key |
| student_code | Unique student ID |
| full_name | Student name |
| class_name | Student class |
| section | Student section |
| roll_number | Student roll number |
| guardian_name | Guardian name |
| guardian_phone | Guardian phone number |
| created_at | Registration date and time |

### Attendance Table

| Field | Description |
|---|---|
| id | Primary key |
| student_id | Student reference |
| attendance_date | Attendance date |
| attendance_time | Attendance time |
| status | Attendance status |
| created_at | Record creation time |

Each student can have only one attendance record per date.

---

## 👁️ Computer Vision and Face Detection

The application uses OpenCV Haar Cascade face detection.

The system can:

- Detect visible faces in camera frames.
- Detect multiple visible faces.
- Display rectangles around detected faces.
- Count detected faces.
- Process uploaded-video samples.
- Process live-camera samples.

The system does not:

- Recognize individual students.
- Match faces against student records.
- Create biometric profiles.
- Store facial templates.
- Use facial recognition for automatic identity verification.

---

## 🚀 Development Roadmap

- [x] Student database integration
- [x] Student registration
- [x] Student search
- [x] Student editing
- [x] Student deletion
- [x] Android camera monitoring
- [x] OpenCV face detection
- [x] Uploaded-video face-presence checks
- [x] Live-camera face-presence checks
- [x] Live bulk-class attendance demonstration
- [x] Individual attendance recording
- [x] Attendance status management
- [x] Attendance history
- [x] Dashboard statistics
- [ ] Advanced attendance report filters
- [ ] CSV or Excel export
- [ ] PDF reports
- [ ] Staff login
- [ ] Role-based permissions
- [ ] Database backup and restore
- [ ] Automated testing
- [ ] Production deployment

---

## 🔐 Privacy and Security

This project is an educational exhibition prototype.

Privacy considerations:

- Use fictional student records for demonstrations.
- Obtain appropriate permission before processing video.
- Process uploaded videos temporarily.
- Do not store facial templates.
- Do not perform biometric identity recognition.
- Require staff supervision for attendance confirmation.
- Protect student information stored in the database.

The application is not intended for unsupervised or production school attendance without additional security, privacy, and reliability testing.

---

## ⚠️ Current Limitations

- The system does not identify individual students automatically.
- Face presence cannot establish student identity.
- Bulk attendance assumes staff have verified the selected class.
- Incorrect class selection may result in incorrect attendance records.
- Staff authentication and role-based permissions are not yet implemented.
- Report export features are still under development.
- Data is stored locally in SQLite.
- Camera performance depends on Wi-Fi quality and mobile camera settings.

---

## 👨‍💻 Developer

**Rupesh Rajbanshi**

GitHub: [RUPESH-RAJBANSHIa](https://github.com/RUPESH-RAJBANSHIa)

---

## ⭐ Acknowledgement

This project demonstrates how Python, Streamlit, OpenCV, and computer vision can be combined to create an educational school attendance management prototype.

Thank you for visiting this repository!
