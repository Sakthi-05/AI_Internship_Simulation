"""Module 1 authentication."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_account
from app.models.user import User
from app.services.auth_service import login, register_student

router = APIRouter(prefix="/api/auth", tags=["Module 1 — Authentication"])


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=1, max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


@router.post("/register", status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if "@" not in payload.email:
        from fastapi import HTTPException

        raise HTTPException(400, "Enter a valid email address")
    result = register_student(db, email=payload.email, password=payload.password, full_name=payload.full_name)
    db.commit()
    return result


@router.post("/login")
def login_route(payload: LoginRequest, db: Session = Depends(get_db)):
    return login(db, email=payload.email, password=payload.password)


@router.get("/me")
def me(account: User = Depends(require_account)):
    return {
        "student_id": account.student_id,
        "role": account.role,
        "email": account.email,
        "full_name": account.full_name,
    }
