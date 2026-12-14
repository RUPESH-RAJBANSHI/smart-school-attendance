import unittest

from services.live_face_tracking import LiveFaceTracker


class LiveFaceTrackerTests(unittest.TestCase):
    def test_tracks_each_student_independently(self):
        tracker = LiveFaceTracker(stable_seconds=5)

        durations, ready = tracker.update({11, 22}, now=10.0)
        self.assertEqual(durations, {11: 0.0, 22: 0.0})
        self.assertEqual(ready, set())

        durations, ready = tracker.update({11, 22}, now=15.0)
        self.assertEqual(durations, {11: 5.0, 22: 5.0})
        self.assertEqual(ready, {11, 22})

    def test_resets_only_the_student_who_disappears(self):
        tracker = LiveFaceTracker(stable_seconds=5)
        tracker.update({11, 22}, now=10.0)

        durations, _ = tracker.update({22}, now=13.0)

        self.assertEqual(durations, {22: 3.0})

    def test_completed_student_is_not_returned_again_until_reset(self):
        tracker = LiveFaceTracker(stable_seconds=5)
        tracker.update({11}, now=1.0)
        _, ready = tracker.update({11}, now=6.0)
        tracker.mark_completed(11)

        _, ready_after_completion = tracker.update({11}, now=7.0)

        self.assertEqual(ready, {11})
        self.assertEqual(ready_after_completion, set())


if __name__ == "__main__":
    unittest.main()
