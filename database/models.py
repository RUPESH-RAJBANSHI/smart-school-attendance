
from sqlalchemy import (
    Column,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database.connection import Base


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)

    student_code = Column(String(30), unique=True, nullable=False)

    full_name = Column(String(100), nullable=False)

    class_name = Column(String(30), nullable=False)

    section = Column(String(20), nullable=True)

    roll_number = Column(String(20), nullable=True)

    guardian_name = Column(String(100), nullable=True)

    guardian_phone = Column(String(20), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    attendance_records = relationship(
        "Attendance",
        back_populates="student",
        cascade="all, delete-orphan",
    )
    face_enrollments = relationship(
        "FaceEnrollment",
        back_populates="student",
        cascade="all, delete-orphan",
    )


class Attendance(Base):
    __tablename__ = "attendance"

    id = Column(Integer, primary_key=True, index=True)

    student_id = Column(
        Integer,
        ForeignKey("students.id"),
        nullable=False,
        index=True,
    )

    attendance_date = Column(Date, nullable=False, index=True)

    attendance_time = Column(Time, nullable=False)

    status = Column(String(20), nullable=False, default="Present")

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    student = relationship("Student", back_populates="attendance_records")

    __table_args__ = (
        UniqueConstraint(
            "student_id",
            "attendance_date",
            name="unique_student_daily_attendance",
        ),
    )


class StaffUser(Base):
    __tablename__ = "staff_users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(80), unique=True, nullable=False, index=True)
    password_hash = Column(String(256), nullable=False)
    role = Column(String(20), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("role IN ('admin', 'staff')", name="valid_staff_role"),
    )

    face_enrollments = relationship(
        "FaceEnrollment",
        back_populates="consent_recorded_by_user",
    )


class FaceEnrollment(Base):
    __tablename__ = "face_enrollments"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(
        Integer,
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    template_ciphertext = Column(LargeBinary, nullable=False)
    model_version = Column(String(80), nullable=False)
    consent_version = Column(String(40), nullable=False)
    consent_recorded_at = Column(DateTime(timezone=True), nullable=False)
    consent_recorded_by = Column(
        Integer,
        ForeignKey("staff_users.id"),
        nullable=False,
    )
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    student = relationship("Student", back_populates="face_enrollments")
    consent_recorded_by_user = relationship(
        "StaffUser",
        back_populates="face_enrollments",
    )
