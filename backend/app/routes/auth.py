"""User service: AUI accounts and login."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select

from ..config import get_settings
from ..models import User
from ..security import DB, CurrentUser, create_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["users"])


class RegisterIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


def user_out(user: User) -> dict:
    return {"id": user.id, "email": user.email, "name": user.name, "role": user.role}


def token_out(user: User) -> dict:
    return {"access_token": create_token(user), "token_type": "bearer", "user": user_out(user)}


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, db: DB) -> dict:
    email = body.email.lower()
    domain = get_settings().aui_email_domain
    if not email.endswith("@" + domain):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Use your @{domain} email.")
    if db.scalar(select(func.count()).select_from(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists.")
    user = User(email=email, name=body.name.strip(), password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    return token_out(user)


@router.post("/login")
def login(body: LoginIn, db: DB) -> dict:
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong email or password.")
    return token_out(user)


@router.get("/me")
def me(user: CurrentUser) -> dict:
    return user_out(user)
