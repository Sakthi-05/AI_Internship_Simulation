"""Register and log in local student accounts."""
from __future__ import annotations

import re
from typing import Any, Dict

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.passwords import fits_bcrypt, hash_password, verify_password, needs_rehash
from app.core.security import create_access_token
from app.models.user import User, new_student_id
from app.services.intelligence_service import get_or_create_profile


_EMAIL_LOCAL = re.compile(r"[a-zA-Z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-zA-Z0-9!#$%&'*+/=?^_`{|}~-]+)*")
_EMAIL_LABEL = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?")


def _register_error(field: str, message: str, status_code: int = 422) -> None:
    raise HTTPException(status_code, {"field": field, "message": message})


def _valid_email(email: str) -> bool:
    local, separator, domain = email.rpartition("@")
    if not separator or not _EMAIL_LOCAL.fullmatch(local) or len(local) > 64:
        return False
    try:
        domain = domain.encode("idna").decode("ascii")
    except UnicodeError:
        return False
    labels = domain.split(".")
    return len(email) <= 255 and len(labels) >= 2 and all(_EMAIL_LABEL.fullmatch(label) for label in labels)


def _token_payload(user: User) -> Dict[str, Any]:
    return {
        "access_token": create_access_token(
            student_id=user.student_id,
            role=user.role,
            email=user.email,
            full_name=user.full_name,
        ),
        "token_type": "bearer",
        "student_id": user.student_id,
        "role": user.role,
        "email": user.email,
        "full_name": user.full_name,
    }


def register_student(db: Session, *, email: str, password: str, full_name: str) -> Dict[str, Any]:
    normalized = email.strip().lower()
    name = full_name.strip()
    if not _valid_email(normalized):
        _register_error("email", "Enter a valid email address.")
    if not name or len(name) > 200:
        _register_error("full_name", "Enter a full name of 1 to 200 characters.")
    if len(password) < 8 or not fits_bcrypt(password):
        _register_error("password", "Use at least 8 characters and at most 72 UTF-8 bytes.")
    existing = db.execute(select(User).where(User.email == normalized)).scalar_one_or_none()
    if existing:
        _register_error("email", "An account with this email already exists", status.HTTP_409_CONFLICT)
    student_id = new_student_id()
    user = User(
        email=normalized,
        password_hash=hash_password(password),
        full_name=name,
        role="student",
        student_id=student_id,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        _register_error("email", "An account with this email already exists", status.HTTP_409_CONFLICT)
    profile = get_or_create_profile(db, student_id)
    profile.full_name = user.full_name
    db.add(profile)
    db.flush()
    return _token_payload(user)


def login(db: Session, *, email: str, password: str) -> Dict[str, Any]:
    user = db.execute(select(User).where(User.email == email.strip().lower())).scalar_one_or_none()
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")

    # Transparently rehash legacy PBKDF2 or outdated hashes upon successful authentication
    if needs_rehash(user.password_hash) and fits_bcrypt(password):
        user.password_hash = hash_password(password)
        db.add(user)
        try:
            db.commit()
            if hasattr(db, "refresh"):
                db.refresh(user)
        except Exception:
            if hasattr(db, "rollback"):
                db.rollback()

    return _token_payload(user)


def get_user_by_student_id(db: Session, student_id: str) -> User | None:
    return db.execute(select(User).where(User.student_id == student_id)).scalar_one_or_none()
