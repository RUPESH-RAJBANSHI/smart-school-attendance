import os
from datetime import datetime, timezone

import numpy as np
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.orm import Session

from database.models import FaceEnrollment
from services.face_recognition import FACE_MODEL_VERSION

CURRENT_FACE_MODEL_VERSION = FACE_MODEL_VERSION
FACE_CONSENT_VERSION = "student-face-consent-v1"
SESSION_STORAGE_MODE = "session"
PERSISTENT_STORAGE_MODE = "persistent"


def get_face_storage_mode() -> str:
    mode = os.getenv("FACE_TEMPLATE_STORAGE_MODE", SESSION_STORAGE_MODE).strip().lower()
    if mode not in {SESSION_STORAGE_MODE, PERSISTENT_STORAGE_MODE}:
        raise RuntimeError(
            "FACE_TEMPLATE_STORAGE_MODE must be 'session' or 'persistent'."
        )
    return mode


def _get_cipher() -> Fernet:
    key = os.getenv("FACE_TEMPLATE_ENCRYPTION_KEY")
    if not key:
        raise RuntimeError(
            "Persistent face storage requires FACE_TEMPLATE_ENCRYPTION_KEY."
        )
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as error:
        raise RuntimeError(
            "FACE_TEMPLATE_ENCRYPTION_KEY is not a valid Fernet key."
        ) from error


def validate_storage_configuration() -> None:
    if get_face_storage_mode() == PERSISTENT_STORAGE_MODE:
        _get_cipher()


def _normalize_template(template: np.ndarray | list[float]) -> np.ndarray:
    normalized = np.asarray(template, dtype=np.float32).reshape(-1)
    if normalized.size == 0 or not np.all(np.isfinite(normalized)):
        raise ValueError("The face template is empty or invalid.")
    return normalized


def create_enrollment(
    db: Session,
    *,
    student_id: int,
    template: np.ndarray | list[float],
    user_id: int,
) -> FaceEnrollment:
    if get_face_storage_mode() != PERSISTENT_STORAGE_MODE:
        raise RuntimeError(
            "Persistent enrollment is disabled in session-only mode."
        )

    ciphertext = _get_cipher().encrypt(
        _normalize_template(template).tobytes()
    )
    enrollment = FaceEnrollment(
        student_id=student_id,
        template_ciphertext=ciphertext,
        model_version=CURRENT_FACE_MODEL_VERSION,
        consent_version=FACE_CONSENT_VERSION,
        consent_recorded_at=datetime.now(timezone.utc),
        consent_recorded_by=user_id,
    )
    db.add(enrollment)
    return enrollment


def load_persistent_templates(
    db: Session,
) -> dict[int, list[list[float]]]:
    if get_face_storage_mode() != PERSISTENT_STORAGE_MODE:
        return {}

    cipher = _get_cipher()
    templates: dict[int, list[list[float]]] = {}
    enrollments = db.query(FaceEnrollment).order_by(FaceEnrollment.id).all()
    for enrollment in enrollments:
        if enrollment.model_version != CURRENT_FACE_MODEL_VERSION:
            raise RuntimeError(
                "A stored face enrollment uses an unsupported model version."
            )
        try:
            raw_template = cipher.decrypt(enrollment.template_ciphertext)
        except InvalidToken as error:
            raise RuntimeError(
                "A stored face enrollment could not be decrypted. "
                "Check the configured encryption key."
            ) from error

        template = np.frombuffer(raw_template, dtype=np.float32)
        template = _normalize_template(template)
        templates.setdefault(enrollment.student_id, []).append(
            template.tolist()
        )
    return templates


def list_enrollments(db: Session) -> list[FaceEnrollment]:
    return (
        db.query(FaceEnrollment)
        .order_by(FaceEnrollment.created_at.desc(), FaceEnrollment.id.desc())
        .all()
    )


def delete_enrollment(db: Session, enrollment_id: int) -> bool:
    enrollment = db.query(FaceEnrollment).filter_by(id=enrollment_id).first()
    if enrollment is None:
        return False
    db.delete(enrollment)
    db.flush()
    return True
