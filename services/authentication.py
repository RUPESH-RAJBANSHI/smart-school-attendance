from dataclasses import dataclass
import hashlib
import hmac
import os
import re

from sqlalchemy.exc import IntegrityError

from database.connection import SessionLocal
from database.models import StaffUser

PASSWORD_ITERATIONS = 300_000
PASSWORD_MIN_LENGTH = 12
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{3,80}$")


@dataclass(frozen=True)
class AuthenticatedUser:
    id: int
    username: str
    role: str
    is_active: bool


def _hash_password(password: str, salt: bytes | None = None) -> str:
    if len(password) < PASSWORD_MIN_LENGTH:
        raise ValueError(
            f"Passwords must contain at least {PASSWORD_MIN_LENGTH} characters."
        )

    salt = salt or os.urandom(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_ITERATIONS,
    )
    return (
        f"pbkdf2_sha256${PASSWORD_ITERATIONS}"
        f"${salt.hex()}${password_hash.hex()}"
    )


def _verify_password(password: str, encoded_hash: str) -> bool:
    try:
        algorithm, iterations, salt_hex, expected_hex = encoded_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            raise ValueError
        expected = bytes.fromhex(expected_hex)
        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations),
        )
    except (ValueError, TypeError) as error:
        raise RuntimeError("A staff password hash is invalid.") from error
    return hmac.compare_digest(actual, expected)


def _identity(user: StaffUser) -> AuthenticatedUser:
    return AuthenticatedUser(
        id=user.id,
        username=user.username,
        role=user.role,
        is_active=user.is_active,
    )


def staff_user_count() -> int:
    db = SessionLocal()
    try:
        return db.query(StaffUser).count()
    finally:
        db.close()


def create_initial_admin(
    username: str,
    password: str,
) -> AuthenticatedUser:
    normalized_username = username.strip().lower()
    if not USERNAME_PATTERN.fullmatch(normalized_username):
        raise ValueError(
            "Use 3–80 characters: letters, numbers, period, underscore, or hyphen."
        )

    db = SessionLocal()
    try:
        if db.query(StaffUser.id).first() is not None:
            raise ValueError("Initial administrator setup is already complete.")

        user = StaffUser(
            username=normalized_username,
            password_hash=_hash_password(password),
            role="admin",
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return _identity(user)
    except IntegrityError as error:
        db.rollback()
        raise ValueError(
            "Administrator setup was completed in another session."
        ) from error
    finally:
        db.close()


def create_staff_user(
    username: str,
    password: str,
    role: str,
) -> None:
    normalized_username = username.strip().lower()
    if not USERNAME_PATTERN.fullmatch(normalized_username):
        raise ValueError(
            "Use 3–80 characters: letters, numbers, period, underscore, or hyphen."
        )
    if role not in {"admin", "staff"}:
        raise ValueError("Choose either the admin or staff role.")

    db = SessionLocal()
    try:
        user = StaffUser(
            username=normalized_username,
            password_hash=_hash_password(password),
            role=role,
            is_active=True,
        )
        db.add(user)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise ValueError("That username already exists.") from error
    finally:
        db.close()


def authenticate_user(
    username: str,
    password: str,
) -> AuthenticatedUser | None:
    normalized_username = username.strip().lower()
    db = SessionLocal()
    try:
        user = db.query(StaffUser).filter_by(
            username=normalized_username,
            is_active=True,
        ).first()
        if user is None or not _verify_password(password, user.password_hash):
            return None
        return _identity(user)
    finally:
        db.close()


def get_active_user(user_id: int) -> AuthenticatedUser | None:
    db = SessionLocal()
    try:
        user = db.query(StaffUser).filter_by(
            id=user_id,
            is_active=True,
        ).first()
        return _identity(user) if user is not None else None
    finally:
        db.close()


def list_staff_users() -> list[AuthenticatedUser]:
    db = SessionLocal()
    try:
        users = db.query(StaffUser).order_by(StaffUser.username).all()
        return [_identity(user) for user in users]
    finally:
        db.close()


def set_staff_user_active(
    user_id: int,
    is_active: bool,
    actor_id: int,
) -> None:
    db = SessionLocal()
    try:
        user = db.query(StaffUser).filter_by(id=user_id).first()
        if user is None:
            raise ValueError("The selected staff account no longer exists.")
        if user_id == actor_id and not is_active:
            raise ValueError("You cannot deactivate your own account.")
        if user.role == "admin" and user.is_active and not is_active:
            active_admin_count = db.query(StaffUser).filter_by(
                role="admin",
                is_active=True,
            ).count()
            if active_admin_count <= 1:
                raise ValueError("At least one active administrator is required.")

        user.is_active = is_active
        db.commit()
    finally:
        db.close()
