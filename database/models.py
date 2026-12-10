
from sqlalchemy import Column, Integer, String, Date, DateTime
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

    qr_code = Column(String(255), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
