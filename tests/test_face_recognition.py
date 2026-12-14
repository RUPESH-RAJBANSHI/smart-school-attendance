import unittest
from unittest.mock import patch

import numpy as np

from services.face_recognition import match_face_template
from services.face_recognition import detect_and_embed_faces


class _CosineRecognizer:
    def match(self, first, second, distance_type):
        first = first.reshape(-1)
        second = second.reshape(-1)
        return float(
            np.dot(first, second)
            / (np.linalg.norm(first) * np.linalg.norm(second))
        )


class _TwoFaceDetector:
    def setInputSize(self, size):
        self.input_size = size

    def detect(self, frame):
        faces = np.array(
            [
                [10, 10, 20, 20, 12, 12, 28, 12, 20, 20, 14, 26, 26, 26, 0.99],
                [50, 10, 20, 20, 52, 12, 68, 12, 60, 20, 54, 26, 66, 26, 0.99],
            ],
            dtype=np.float32,
        )
        return None, faces


class _TwoFaceRecognizer:
    def alignCrop(self, frame, face):
        return face

    def feature(self, aligned_face):
        return np.array([[1.0, 0.0]], dtype=np.float32)


class MatchFaceTemplateTests(unittest.TestCase):
    def setUp(self):
        self.recognizer = _CosineRecognizer()
        self.load_models = patch(
            "services.face_recognition._load_models",
            return_value=(None, self.recognizer),
        )
        self.load_models.start()
        self.addCleanup(self.load_models.stop)

    def test_returns_student_for_confident_unique_match(self):
        query = np.array([1.0, 0.0], dtype=np.float32)

        student_id, score = match_face_template(
            query,
            {
                12: [0.99, 0.01],
                24: [0.0, 1.0],
            },
        )

        self.assertEqual(student_id, 12)
        self.assertGreater(score, 0.99)

    def test_rejects_low_confidence_match(self):
        query = np.array([1.0, 0.0], dtype=np.float32)

        student_id, score = match_face_template(
            query,
            {12: [-1.0, 0.0]},
        )

        self.assertIsNone(student_id)
        self.assertLess(score, 0.363)

    def test_rejects_ambiguous_match(self):
        query = np.array([1.0, 0.0], dtype=np.float32)

        student_id, _ = match_face_template(
            query,
            {
                12: [1.0, 0.0],
                24: [1.0, 0.0],
            },
        )

        self.assertIsNone(student_id)

    def test_compares_multiple_enrollments_per_student(self):
        query = np.array([0.0, 1.0], dtype=np.float32)

        student_id, score = match_face_template(
            query,
            {
                12: [
                    [1.0, 0.0],
                    [0.0, 1.0],
                ],
                24: [[1.0, 0.0]],
            },
        )

        self.assertEqual(student_id, 12)
        self.assertGreater(score, 0.99)

    def test_detects_each_face_in_a_frame(self):
        with patch(
            "services.face_recognition._load_models",
            return_value=(_TwoFaceDetector(), _TwoFaceRecognizer()),
        ):
            detected_faces, preview = detect_and_embed_faces(
                np.zeros((80, 100, 3), dtype=np.uint8)
            )

        self.assertEqual(len(detected_faces), 2)
        self.assertEqual(detected_faces[0].box, (10, 10, 20, 20))
        self.assertEqual(detected_faces[1].box, (50, 10, 20, 20))
        self.assertEqual(preview.shape, (80, 100, 3))


if __name__ == "__main__":
    unittest.main()
