
from sqlalchemy import (
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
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
