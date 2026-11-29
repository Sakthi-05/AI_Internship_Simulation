"""
JWT issuance and validation.

Module 1 issues expiring access tokens on register and login.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models.user import User
from app.models.internship_timing import StudentSuspension

ACCESS_TOKEN_HOURS = 24

bearer_scheme = HTTPBearer(auto_error=False)


class CurrentUser(BaseModel):
    student_id: str
    role: Optional[str] = None
    raw_claims: dict


def create_access_token(*, student_id: str, role: str, email: Optional[str] = None, full_name: Optional[str] = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": student_id,
        "student_id": student_id,
        "role": role,
        "email": email,
        "full_name": full_name,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=ACCESS_TOKEN_HOURS)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require_exp": True, "require_sub": True},
        )
        subject = payload["sub"]
        if (not isinstance(subject, str) or not subject.strip() or subject.strip() != subject or len(subject) > 100
                or payload.get("student_id", subject) != subject or type(payload["exp"]) is not int):
            raise JWTError("Invalid identity or expiry claims")
        return payload
    except (JWTError, TypeError, OverflowError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> CurrentUser:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_token(credentials.credentials)
    return CurrentUser(
        student_id=payload["sub"],
        role=payload.get("role"),
        raw_claims=payload,
    )


def require_account(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    account = db.scalar(select(User).where(User.student_id == user.student_id))
    if account is None:
        raise HTTPException(401, "Account no longer exists", headers={"WWW-Authenticate": "Bearer"})
    if account.role != user.role:
        raise HTTPException(403, "Account permissions have changed")
    if account.role == "student":
        suspension = db.get(StudentSuspension, account.student_id)
        if suspension and suspension.restored_at is None:
            raise HTTPException(403, {"code": "ACCOUNT_SUSPENDED"})
    return account


def require_student(account: User = Depends(require_account)) -> str:
    if account.role != "student":
        raise HTTPException(403, "A student account is required")
    return account.student_id


def require_role(*allowed_roles: str):
    """Dependency factory for simple role-based access control."""

    def _checker(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)) -> CurrentUser:
        if allowed_roles and user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' is not permitted to access this resource",
            )
        # Admin claims are not sufficient on their own: the role must still
        # match the persisted account, preventing dev-token/stale-claim bypasses.
        if any(role in {"admin", "administrator"} for role in allowed_roles):
            account = db.execute(select(User.role).where(User.student_id == user.student_id)).scalar_one_or_none()
            if account != user.role:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="An administrator account is required to access this resource",
                )
        return user

    return _checker
