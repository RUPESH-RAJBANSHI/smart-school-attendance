from functools import lru_cache
import os
from pathlib import Path
import tempfile
import threading
from dataclasses import dataclass
from collections.abc import Mapping

import cv2
import numpy as np

from services.video_face_detection import (
    ALLOWED_VIDEO_EXTENSIONS,
    MAX_SAMPLED_FRAMES,
    MAX_VIDEO_DURATION_SECONDS,
    MAX_VIDEO_SIZE_BYTES,
)

MODEL_DIRECTORY = (
    Path(__file__).resolve().parent.parent / "assets" / "models"
)
YUNET_MODEL_PATH = MODEL_DIRECTORY / "face_detection_yunet_2023mar.onnx"
SFACE_MODEL_PATH = MODEL_DIRECTORY / "face_recognition_sface_2021dec.onnx"
FACE_MATCH_THRESHOLD = 0.363
FACE_MATCH_MARGIN = 0.05
FACE_MODEL_VERSION = "yunet-2023mar+sface-2021dec-v1"

_MODEL_LOCK = threading.Lock()


@dataclass(frozen=True)
class DetectedFace:
    embedding: np.ndarray
    box: tuple[int, int, int, int]


@lru_cache(maxsize=1)
def _load_models():
    if not YUNET_MODEL_PATH.is_file() or not SFACE_MODEL_PATH.is_file():
        raise RuntimeError(
            "Face matching models are missing from assets/models."
        )

    required_apis = (
        hasattr(cv2, "FaceDetectorYN_create")
        and hasattr(cv2, "FaceRecognizerSF_create")
    )
    if not required_apis:
        raise RuntimeError(
            "Face matching requires OpenCV 4.10 or later."
        )

    try:
        detector = cv2.FaceDetectorYN_create(
            str(YUNET_MODEL_PATH),
            "",
            (320, 320),
            0.9,
            0.3,
            5000,
        )
        recognizer = cv2.FaceRecognizerSF_create(
            str(SFACE_MODEL_PATH),
            "",
        )
    except cv2.error as error:
        raise RuntimeError(
            "OpenCV could not load the local face matching models."
        ) from error

    return detector, recognizer


def detect_and_embed_faces(
    frame: np.ndarray,
) -> tuple[list[DetectedFace], np.ndarray]:
    if frame is None or frame.ndim != 3:
        raise ValueError("A valid color frame is required for face matching.")

    frame_width = frame.shape[1]
    if frame_width > 640:
        scale = 640 / frame_width
        frame = cv2.resize(
            frame,
            (
                640,
                max(1, int(frame.shape[0] * scale)),
            ),
            interpolation=cv2.INTER_AREA,
        )

    height, width = frame.shape[:2]
    detector, recognizer = _load_models()
    display_frame = frame.copy()

    try:
        with _MODEL_LOCK:
            detector.setInputSize((width, height))
            _, faces = detector.detect(frame)
            if faces is None:
                return [], display_frame

            detected_faces = []
            for face in faces:
                aligned_face = recognizer.alignCrop(frame, face[:14])
                feature = recognizer.feature(aligned_face)
                embedding = np.asarray(feature, dtype=np.float32).reshape(-1)
                norm = np.linalg.norm(embedding)
                if not np.isfinite(norm) or norm == 0:
                    raise ValueError(
                        "Could not create a valid face template from this frame."
                    )
                x, y, face_width, face_height = face[:4].astype(int)
                box = (int(x), int(y), int(face_width), int(face_height))
                cv2.rectangle(
                    display_frame,
                    (x, y),
                    (x + face_width, y + face_height),
                    (0, 255, 0),
                    2,
                )
                detected_faces.append(
                    DetectedFace(
                        embedding=embedding / norm,
                        box=box,
                    )
                )
    except cv2.error as error:
        raise ValueError(
            "OpenCV could not detect or process a face in this frame."
        ) from error

    return detected_faces, display_frame


def extract_face_template(frame: np.ndarray) -> np.ndarray:
    detected_faces, _ = detect_and_embed_faces(frame)
    if len(detected_faces) != 1:
        raise ValueError(
            "Enrollment requires exactly one clear face in the frame."
        )
    return detected_faces[0].embedding


def extract_face_template_from_video(
    video_bytes: bytes,
    filename: str,
) -> np.ndarray:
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
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as file:
            temporary_path = file.name
            file.write(video_bytes)

        capture = cv2.VideoCapture(temporary_path)
        if not capture.isOpened():
            raise ValueError(
                "OpenCV could not read this video. Try exporting it as MP4."
            )

        fps = capture.get(cv2.CAP_PROP_FPS)
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        if fps <= 0 or frame_count <= 0:
            raise ValueError("The uploaded video has no readable frames.")
        if frame_count / fps > MAX_VIDEO_DURATION_SECONDS:
            raise ValueError(
                f"Keep the video to {MAX_VIDEO_DURATION_SECONDS} seconds or less."
            )

        sample_count = min(frame_count, MAX_SAMPLED_FRAMES)
        frame_indexes = np.linspace(
            0,
            frame_count - 1,
            num=sample_count,
            dtype=int,
        )
        embeddings = []

        for frame_index in frame_indexes:
            capture.set(cv2.CAP_PROP_POS_FRAMES, int(frame_index))
            success, frame = capture.read()
            if not success:
                continue

            frame_faces, _ = detect_and_embed_faces(frame)
            if len(frame_faces) == 1:
                embeddings.append(frame_faces[0].embedding)

        if len(embeddings) < 3:
            raise ValueError(
                "The video must show exactly one clear face in at least "
                "three sampled frames."
            )

        template = np.mean(embeddings, axis=0)
        norm = np.linalg.norm(template)
        if not np.isfinite(norm) or norm == 0:
            raise ValueError("Could not create a stable face template from the video.")
        return (template / norm).astype(np.float32)
    except cv2.error as error:
        raise ValueError(
            "OpenCV could not process this video for face matching."
        ) from error
    finally:
        if capture is not None:
            capture.release()
        if temporary_path is not None:
            try:
                os.remove(temporary_path)
            except FileNotFoundError:
                pass


def match_face_template(
    query_embedding: np.ndarray,
    templates: Mapping[int, np.ndarray | list[float] | list[list[float]]],
) -> tuple[int | None, float]:
    if not templates:
        return None, 0.0

    _, recognizer = _load_models()
    query = np.asarray(query_embedding, dtype=np.float32).reshape(1, -1)
    if query.size == 0 or not np.all(np.isfinite(query)):
        raise ValueError("The live face template is invalid.")
    candidates = []

    try:
        with _MODEL_LOCK:
            for student_id, stored_embedding in templates.items():
                stored_templates = np.asarray(
                    stored_embedding,
                    dtype=np.float32,
                )
                if stored_templates.ndim == 1:
                    stored_templates = stored_templates.reshape(1, -1)
                if stored_templates.ndim != 2 or stored_templates.shape[0] == 0:
                    raise ValueError("A saved face template is invalid.")
                student_scores = []
                for stored_template in stored_templates:
                    template = stored_template.reshape(1, -1)
                    if template.shape != query.shape:
                        raise ValueError(
                            "A saved face template has an incompatible format."
                        )
                    if not np.all(np.isfinite(template)):
                        raise ValueError("A saved face template is invalid.")
                    student_scores.append(
                        float(
                            recognizer.match(
                                template,
                                query,
                                cv2.FaceRecognizerSF_FR_COSINE,
                            )
                        )
                    )
                score = max(student_scores)
                if not np.isfinite(score):
                    raise ValueError("OpenCV returned an invalid face-match score.")
                candidates.append((int(student_id), score))
    except cv2.error as error:
        raise RuntimeError(
            "OpenCV could not compare the face template."
        ) from error

    if not candidates:
        return None, 0.0

    candidates.sort(key=lambda candidate: candidate[1], reverse=True)
    best_student_id, best_score = candidates[0]
    if best_score < FACE_MATCH_THRESHOLD:
        return None, best_score

    if (
        len(candidates) > 1
        and best_score - candidates[1][1] < FACE_MATCH_MARGIN
    ):
        return None, best_score

    return best_student_id, best_score
