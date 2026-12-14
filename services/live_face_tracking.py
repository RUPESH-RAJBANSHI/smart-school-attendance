class LiveFaceTracker:
    def __init__(self, stable_seconds: float) -> None:
        if stable_seconds <= 0:
            raise ValueError("stable_seconds must be greater than zero.")
        self.stable_seconds = stable_seconds
        self._first_seen: dict[int, float] = {}
        self._completed: set[int] = set()

    def reset(self) -> None:
        self._first_seen.clear()
        self._completed.clear()

    def update(
        self,
        matched_student_ids: set[int],
        now: float,
    ) -> tuple[dict[int, float], set[int]]:
        for student_id in tuple(self._first_seen):
            if student_id not in matched_student_ids:
                del self._first_seen[student_id]

        durations = {}
        ready = set()
        for student_id in matched_student_ids:
            if student_id not in self._first_seen:
                self._first_seen[student_id] = now
            duration = max(0.0, now - self._first_seen[student_id])
            durations[student_id] = duration
            if (
                duration >= self.stable_seconds
                and student_id not in self._completed
            ):
                ready.add(student_id)
        return durations, ready

    def mark_completed(self, student_id: int) -> None:
        self._completed.add(student_id)
