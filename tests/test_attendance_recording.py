import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from database.connection import Base
from database.models import Attendance, Student
from modules.attendance import record_attendance


class AttendanceRecordingTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
        )
        with Session(self.engine) as db:
            student = Student(
                student_code="S-100",
                full_name="Test Student",
                class_name="Class 1",
            )
            db.add(student)
            db.commit()
            self.student_id = student.id
        self.session = self.session_factory()
        self.session_patch = patch(
            "modules.attendance.SessionLocal",
            return_value=self.session,
        )
        self.session_patch.start()
        self.addCleanup(self.session_patch.stop)

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def test_present_is_recorded_once_for_student_and_date(self):
        first_recorded, _ = record_attendance(self.student_id)
        second_recorded, message = record_attendance(self.student_id)

        self.assertTrue(first_recorded)
        self.assertTrue(second_recorded)
        self.assertIn("already marked present", message)
        self.assertEqual(self.session.query(Attendance).count(), 1)

    def test_live_present_updates_same_day_absent_record(self):
        record_attendance(self.student_id, "Absent")

        recorded, _ = record_attendance(self.student_id, "Present")

        attendance = self.session.query(Attendance).one()
        self.assertTrue(recorded)
        self.assertEqual(attendance.status, "Present")
        self.assertEqual(self.session.query(Attendance).count(), 1)


if __name__ == "__main__":
    unittest.main()
