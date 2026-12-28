"""Module 1 authentication."""
from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_account
from app.models.user import User
from app.services.auth_service import login, register_student

class AuthRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def validate(request: Request):
            try:
                return await handler(request)
            except RequestValidationError as exc:
                # Validation errors must never echo input such as a password.
                field = exc.errors()[0]["loc"][-1]
                messages = {
                    "email": "Enter a valid email address.",
                    "full_name": "Enter a full name of 1 to 200 characters.",
                    "password": "Enter a valid password.",
                }
                if field not in messages:
                    field = None
                return JSONResponse(status_code=422, content={
                    "detail": {"field": field, "message": messages.get(field, "Invalid authentication request.")},
                })

        return validate


router = APIRouter(prefix="/api/auth", tags=["Module 1 — Authentication"], route_class=AuthRoute)


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=1, max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


@router.post("/register", status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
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
