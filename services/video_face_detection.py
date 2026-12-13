from dataclasses import dataclass
import os
from pathlib import Path
import tempfile
import time
from typing import Callable

import cv2
import numpy as np
from functools import lru_cache


MAX_VIDEO_SIZE_BYTES = 25 * 1024 * 1024
MAX_VIDEO_DURATION_SECONDS = 20
MAX_SAMPLED_FRAMES = 30
LIVE_CAPTURE_SECONDS = 5
LIVE_CAPTURE_SAMPLES = 10
MIN_LIVE_FACE_FRAMES = 3
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}


@dataclass(frozen=True)
class VideoFaceDetection:
    frames_checked: int
    frames_with_faces: int
    max_faces: int


@lru_cache(maxsize=1)
def _create_face_detector():
    detector = cv2.CascadeClassifier(
        cv2.data.haarcascades
        + "haarcascade_frontalface_default.xml"
    )
    if detector.empty():
        raise RuntimeError("OpenCV's face detection model could not be loaded.")
    return detector


def _inspect_frame(frame, detector):
    height, width = frame.shape[:2]
    scale = min(640 / width, 480 / height, 1.0)
    if scale < 1:
        frame = cv2.resize(
            frame,
            (int(width * scale), int(height * scale)),
            interpolation=cv2.INTER_AREA,
        )

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    faces = detector.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(30, 30),
    )
    for (x, y, w, h) in faces:
        cv2.rectangle(
            frame,
            (x, y),
            (x + w, y + h),
            (0, 255, 0),
            2,
        )
        cv2.putText(
            frame,
            "Face Detected",
            (x, max(20, y - 10)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2,
        )
    return len(faces), frame


def detect_faces_in_frame(frame: np.ndarray) -> tuple[int, np.ndarray]:
    detector = _create_face_detector()
    return _inspect_frame(frame, detector)


def detect_faces_in_live_stream(
    read_frame: Callable[[], tuple[np.ndarray | None, float | None]],
    on_sample: Callable[[np.ndarray, int, int, int], None] | None = None,
) -> VideoFaceDetection:
    detector = _create_face_detector()
    started_at = time.monotonic()
    deadline = started_at + LIVE_CAPTURE_SECONDS + 3
    last_frame_time = None
    next_sample_at = started_at
    frames_checked = 0
    frames_with_faces = 0
    max_faces = 0

    try:
        for _ in range(LIVE_CAPTURE_SAMPLES):
            if time.monotonic() >= deadline:
                break

            while time.monotonic() < next_sample_at:
                time.sleep(0.05)

            frame = None
            frame_time = None
            while time.monotonic() < deadline:
                candidate, candidate_time = read_frame()
                if (
                    candidate is not None
                    and candidate_time is not None
                    and candidate_time > (last_frame_time or 0)
                    and time.monotonic() - candidate_time < 1
                ):
                    frame = candidate
                    frame_time = candidate_time
                    break
                time.sleep(0.05)

            if frame is None:
                break

            last_frame_time = frame_time
            face_count, preview_frame = _inspect_frame(frame, detector)
            frames_checked += 1
            if face_count:
                frames_with_faces += 1
                max_faces = max(max_faces, face_count)

            if on_sample is not None:
                on_sample(
                    preview_frame,
                    frames_checked,
                    LIVE_CAPTURE_SAMPLES,
                    face_count,
                )

            next_sample_at = max(next_sample_at, time.monotonic()) + (
                LIVE_CAPTURE_SECONDS / LIVE_CAPTURE_SAMPLES
            )

        if frames_checked == 0:
            raise ValueError(
                "No live camera frames were received. Check the camera address and connection."
            )

        return VideoFaceDetection(
            frames_checked=frames_checked,
            frames_with_faces=frames_with_faces,
            max_faces=max_faces,
        )
    except cv2.error as error:
        raise ValueError(
            "OpenCV could not process the live camera frames."
        ) from error


def detect_faces_in_video(video_bytes: bytes, filename: str) -> VideoFaceDetection:
    if not video_bytes:
        raise ValueError("The uploaded video is empty.")

    if len(video_bytes) > MAX_VIDEO_SIZE_BYTES:
        raise ValueError("The video is larger than the 25 MB limit.")

    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_VIDEO_EXTENSIONS:
        raise ValueError("Upload an MP4, MOV, AVI, MKV, or WebM video.")

    temporary_path = None
    capture = None

    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temporary_file:
            temporary_path = temporary_file.name
            temporary_file.write(video_bytes)

        capture = cv2.VideoCapture(temporary_path)
        if not capture.isOpened():
            raise ValueError(
                "OpenCV could not read this video. Try exporting it as MP4."
            )

        fps = capture.get(cv2.CAP_PROP_FPS)
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))

        if fps <= 0 or frame_count <= 0:
            raise ValueError("The uploaded video has no readable frames.")

        duration_seconds = frame_count / fps
        if duration_seconds > MAX_VIDEO_DURATION_SECONDS:
            raise ValueError(
                f"Keep the video to {MAX_VIDEO_DURATION_SECONDS} seconds or less."
            )

        detector = _create_face_detector()

        sample_count = min(frame_count, MAX_SAMPLED_FRAMES)
        frame_indexes = np.linspace(
            0,
            frame_count - 1,
            num=sample_count,
            dtype=int,
        )

        frames_checked = 0
        frames_with_faces = 0
        max_faces = 0

        for frame_index in frame_indexes:
            capture.set(cv2.CAP_PROP_POS_FRAMES, int(frame_index))
            success, frame = capture.read()
            if not success:
                continue

            face_count, _ = _inspect_frame(frame, detector)
            frames_checked += 1
            if face_count:
                frames_with_faces += 1
                max_faces = max(max_faces, face_count)

        if frames_checked == 0:
            raise ValueError("No readable video frames were found.")

        return VideoFaceDetection(
            frames_checked=frames_checked,
            frames_with_faces=frames_with_faces,
            max_faces=max_faces,
        )
    except cv2.error as error:
        raise ValueError(
            "OpenCV could not process this video. Try exporting it as MP4."
        ) from error
    finally:
        if capture is not None:
            capture.release()
        if temporary_path is not None:
            try:
                os.remove(temporary_path)
            except FileNotFoundError:
                pass
