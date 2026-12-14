import os
import unittest
from unittest.mock import patch

import numpy as np
from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from database.connection import Base
from database.models import FaceEnrollment, StaffUser, Student
from services.face_enrollment_storage import (
    create_enrollment,
    load_persistent_templates,
)


class FaceEnrollmentStorageTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.db.add_all(
            [
                Student(
                    student_code="S-100",
                    full_name="Test Student",
                    class_name="Class 1",
                ),
                StaffUser(
                    username="admin",
                    password_hash="test-hash",
                    role="admin",
                    is_active=True,
                ),
            ]
        )
        self.db.commit()
        self.student_id = self.db.query(Student.id).scalar()
        self.user_id = self.db.query(StaffUser.id).scalar()
        self.environment = patch.dict(
            os.environ,
            {
                "FACE_TEMPLATE_STORAGE_MODE": "persistent",
                "FACE_TEMPLATE_ENCRYPTION_KEY": Fernet.generate_key().decode(),
            },
            clear=False,
        )
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_round_trips_multiple_enrollments_encrypted_at_rest(self):
        first_template = np.array([0.6, 0.8], dtype=np.float32)
        second_template = np.array([0.8, 0.6], dtype=np.float32)
        create_enrollment(
            self.db,
            student_id=self.student_id,
            template=first_template,
            user_id=self.user_id,
        )
        create_enrollment(
            self.db,
            student_id=self.student_id,
            template=second_template,
            user_id=self.user_id,
        )
        self.db.commit()

        enrollment = self.db.query(FaceEnrollment).first()
        self.assertNotIn(first_template.tobytes(), enrollment.template_ciphertext)
        self.assertEqual(
            load_persistent_templates(self.db)[self.student_id],
            [first_template.tolist(), second_template.tolist()],
        )

    def test_wrong_encryption_key_fails_closed(self):
        create_enrollment(
            self.db,
            student_id=self.student_id,
            template=np.array([0.6, 0.8], dtype=np.float32),
            user_id=self.user_id,
        )
        self.db.commit()
        with patch.dict(
            os.environ,
            {"FACE_TEMPLATE_ENCRYPTION_KEY": Fernet.generate_key().decode()},
        ):
            with self.assertRaisesRegex(RuntimeError, "could not be decrypted"):
                load_persistent_templates(self.db)

    def test_session_mode_refuses_database_persistence(self):
        with patch.dict(
            os.environ,
            {"FACE_TEMPLATE_STORAGE_MODE": "session"},
        ):
            with self.assertRaisesRegex(RuntimeError, "disabled"):
                create_enrollment(
                    self.db,
                    student_id=self.student_id,
                    template=np.array([0.6, 0.8], dtype=np.float32),
                    user_id=self.user_id,
                )


if __name__ == "__main__":
    unittest.main()
