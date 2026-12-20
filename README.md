# 🎓 Smart AI-Based School Attendance Management System

A Python and Streamlit-based school attendance management system using SQLite, OpenCV, and computer vision.

This project was developed as a school exhibition prototype to demonstrate how computer vision and camera monitoring can support student attendance management.

The application integrates an Android mobile phone as an IP camera, allowing live video monitoring, face detection, and local face matching. Session-only enrollment is the default; authorized deployments can explicitly enable encrypted persistent templates.

---

## 📌 Project Overview

The Smart AI-Based School Attendance Management System provides a simple interface for managing student information, monitoring camera feeds, recording attendance, and viewing attendance statistics.

The system combines traditional attendance management with computer vision-based face recognition.

**Important:** Local face matching uses YuNet and SFace models. Session-only enrollment is the default. Persistent mode encrypts face templates in SQLite and requires a separately managed Fernet key. Matching thresholds require validation before real school use.

---

## ✨ Features

### 1. Dashboard
- Total registered students
- Present students today
- Absent students today
- Students not yet marked
- Today's attendance table
- Recent attendance activity
- Attendance status and recording time

### 2. Student Management
- Register new students
- Search students by ID or name
- Edit student information
- Delete student records
- View registered students
- Required student ID, name, and class
- Optional section, roll number, guardian name, and guardian phone
- Live/video face enrollment for local matching
- Multiple enrollment templates per student
- Session-only templates by default; optional encrypted persistent storage
- Consent confirmation recorded with persistent enrollments

### 3. Attendance Management
- Live attendance for multiple independently matched faces in one frame
- Automatic Present after each confident match remains stable for five seconds
- Continuous live-camera attendance monitoring
- Manually mark a whole class using the bulk attendance controls
- Unknown and ambiguous faces are not marked Present
- Unknown camera frames are displayed but not retained as attendance captures
- Prevent duplicate daily attendance records
- Manual attendance recording
- Non-biometric manual attendance alternative
- Individual student status selection
- Whole-class attendance status selection
- Uploaded-video attendance demonstration
- Staff confirmation for uploaded-video attendance
- Daily attendance history
- Daily, weekly, monthly, and custom attendance reports
- Search by student name/ID, filter by class/status, and export CSV, Excel, or PDF
- Admin-only database backup and validated restore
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
| OpenCV 4.14.0 | YuNet face detection and SFace face matching |
| Cryptography | Fernet encryption for persistent face templates |
| NumPy | Image processing |
| Pandas | Data management and tables |
| OpenPyXL | Excel report generation |
| ReportLab | PDF report generation |
| Plotly | Data visualization |
| Pillow | Image processing |
| QR Code | Optional attendance support |
| Android IP Webcam | Live mobile camera streaming |
| VS Code | Development environment |

The YuNet and SFace model files are included under `assets/models`; their MIT and Apache 2.0 license texts are included alongside the models.

---

## 📂 Project Structure

```text
smart-school-attendance/
│
├── app.py
├── requirements.txt
├── README.md
├── .gitignore
├── .env.example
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
│   ├── authentication.py
│   ├── attendance.py
│   ├── reports.py
│   ├── settings.py
│   ├── students.py
│   └── camera.py
│
├── services/
│   ├── authentication.py
│   ├── database_backup.py
│   ├── face_enrollment_storage.py
│   ├── face_recognition.py
│   ├── live_face_tracking.py
│   └── video_face_detection.py
│
├── tests/
│   ├── test_authentication.py
│   ├── test_database_backup.py
│   ├── test_face_enrollment_storage.py
│   ├── test_face_recognition.py
│   ├── test_live_face_tracking.py
│   └── test_reports.py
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

### 5. Choose the face-template storage mode

Session-only mode is the default and does not persist face templates:

```text
FACE_TEMPLATE_STORAGE_MODE=session
```

For authorized persistent testing, set these values in a local `.env` file
(never commit that file):

```text
FACE_TEMPLATE_STORAGE_MODE=persistent
FACE_TEMPLATE_ENCRYPTION_KEY=<a generated Fernet key>
```

Generate a key using:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Keep the key separate from database backups. Losing or changing the key makes
persisted face templates unreadable. The app fails closed if persistent mode
has a missing or invalid key.

### 6. Initialize the Database

```bash
python -m database.init_db
```

### 7. Run the Application

```bash
python -m streamlit run app.py
```

Open the application in your browser:

```text
http://localhost:8501
```

On first run, create the administrator account with a strong password of at
least 12 characters. Do this on a trusted machine before exposing the app to
other devices. The administrator can create staff accounts in Settings.

---

## 📱 Android Camera Setup

The application supports a webcam connected to the computer running Streamlit,
or an Android phone streaming over the local network.

### Use the PC webcam

1. Run the app on your computer with `python -m streamlit run app.py`.
2. Open it at `http://localhost:8501` on that same computer.
3. In Camera Monitoring, Attendance, or student enrollment, choose **PC webcam**.
4. Click the button to start the camera.

The app opens the computer's default webcam (camera index 0). Allow camera
access if Windows prompts you, and close other apps that may already be using
the camera. When the app runs on another computer or a cloud host, **PC webcam**
refers to that host's camera, not the camera on your browser device.
The displayed preview updates continuously (targeting about 10 frames per
second); actual speed depends on the computer and camera. Live attendance and
enrollment continue processing camera frames between preview updates.

### Use an Android phone camera

1. Install an IP Webcam application on your Android phone.
2. Connect your phone and computer to the same Wi-Fi network.
3. Start the camera server on your phone and copy the displayed IP address.
4. Choose **Android IP camera**, then enter its base address, for example:

   ```text
   http://192.168.1.3:8080
   ```

The app automatically appends `/video` to the address.
For lower network delay, set the Android camera app's stream resolution to
640x480 or lower and keep the phone and computer on the same Wi-Fi network.

---

## 👨‍🎓 How Student Registration Works

1. Open the Students page.
2. Select the student registration option.
3. Enter the student ID, full name, and class.
4. Provide optional student information.
5. Use the available video or camera demonstration if applicable.
6. Confirm the required permission.
7. Submit the registration form.

Uploaded videos are processed temporarily and removed after processing. Raw
video and face images are not stored in the student database. The selected
storage mode controls whether the derived face template is session-only or
encrypted in SQLite.

---

## 📸 Face Enrollment and Live Attendance

The app creates a local face template during student registration. The same
YuNet/SFace models are used for enrollment and live recognition. Persistent
enrollments are versioned and associated with a student, consent attestation,
recording staff account, and timestamp.

Steps:

1. Register each student using live video or an enrollment video.
2. Confirm permission and verify the video shows the named student.
3. For students already registered, use **Enroll or refresh an existing student's face template** to add another enrollment.
4. Open Attendance, select Live Camera, and start face detection.
5. Multiple enrolled students can be matched independently in the same frame. Each student is marked Present after their confident match remains stable for five seconds.

**Default demo storage:** Templates are held in memory in the current browser session only. Re-enroll students after opening a new session or restarting the app.

**Authorized persistent mode:** Encrypted templates are stored in the `face_enrollments` table. Admins can inspect consent metadata and delete enrollment records in Settings. Deletion uses SQLite secure-delete behavior, but any separately retained database backups must also be managed and deleted under the school's retention policy.

**Important:** The consent checkbox records a staff attestation; it does not itself establish legal consent. Obtain school authorization and parent/guardian consent before enrolling a student's face. Face matching can make mistakes and has no liveness/anti-spoof check. Unknown or ambiguous faces are labeled and not recorded.

---

## 📝 Individual Attendance

### Uploaded Video Demonstration

1. Select Upload a Video.
2. Select a fictional student record.
3. Upload a short video.
4. Confirm permission to process the video.
5. Confirm that the selected student is visible.
6. Submit the attendance form.

Uploaded-video attendance remains staff-confirmed and uses face presence only; automatic identity matching is available in live-camera attendance.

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

### Staff Users and Face Enrollments

- Staff accounts store PBKDF2 password hashes and an admin/staff role.
- Each persistent face enrollment is a separate row linked to a student and
  the staff account that recorded the consent attestation.
- Face templates are Fernet-encrypted at rest. The encryption key is supplied
  through the local environment and is not stored in SQLite.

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

Live-camera attendance uses YuNet and SFace to compare each detected face with
enrolled templates. Multiple faces can be matched independently. Unknown faces
are not retained as attendance captures. The system has no liveness/anti-spoof
check.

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
- [x] Session-only face-template matching
- [x] Optional encrypted persistent face enrollment with consent metadata
- [x] Staff login and admin/staff page access
- [x] Multi-face live recognition and per-student five-second attendance
- [x] Unknown-face rejection without retaining live captures
- [x] Focused face-match confidence tests
- [x] Individual attendance recording
- [x] Attendance status management
- [x] Attendance history
- [x] Dashboard statistics
- [x] Daily/weekly/monthly/custom report filters
- [x] CSV, Excel, and PDF exports
- [x] Admin-only backup and validated restore
- [x] Authentication, enrollment storage, report, and backup unit tests
- [ ] Attendance/database integration tests
- [ ] End-to-end camera recognition tests
- [ ] Liveness/anti-spoof protection
- [ ] Production deployment

---

## 🔐 Privacy and Security

This project is an educational exhibition prototype.

Privacy considerations:

- Use fictional student records for demonstrations.
- Obtain documented school authorization and parent/guardian consent before
  enrolling or matching student faces.
- Process uploaded videos temporarily; do not retain raw face images.
- Keep session-only mode for exhibitions unless persistent storage is approved.
- In persistent mode, protect the Fernet key and database backups separately.
- Use admin accounts for enrollment management; restrict app access to trusted
  staff.
- Require staff supervision and verify matches before relying on attendance records.
- Protect student information stored in the database.

The application is not intended for unsupervised or production school attendance without additional security, privacy, and reliability testing.

---

## ⚠️ Current Limitations

- Persistent template encryption protects embeddings, not the rest of the
  SQLite database; protect the database file and backups.
- Recognition thresholds have not been calibrated for a real school's student population.
- The system has no liveness or anti-spoof detection.
- False matches or missed matches are possible; staff should verify records.
- SQLite backup/restore should be tested on a separate copy before school use.
- Real Android-camera performance and multi-person recognition still require
  end-to-end testing.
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
