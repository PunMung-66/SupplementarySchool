from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from sqlmodel import Session

from .config import settings
from .db import get_session
from .models import Role, StaffUser

COOKIE_NAME = "km_session"
ALGORITHM = "HS256"
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def create_token(user: StaffUser) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def _token_from_request(request: Request) -> str | None:
    header = request.headers.get("Authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.cookies.get(COOKIE_NAME)


SessionDep = Annotated[Session, Depends(get_session)]


def get_current_user(request: Request, session: SessionDep) -> StaffUser:
    token = _token_from_request(request)
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "กรุณาเข้าสู่ระบบ"
    )
    if not token:
        raise unauthorized
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise unauthorized
    user = session.get(StaffUser, user_id)
    if user is None or not user.is_active:
        raise unauthorized
    return user


def require_roles(*roles: Role):
    allowed = {r.value for r in roles}

    def checker(user: Annotated[StaffUser, Depends(get_current_user)]) -> StaffUser:
        if user.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "ไม่มีสิทธิ์ใช้งานส่วนนี้")
        return user

    return checker


# Phase 1: admin and staff can use everything (teachers come later).
StaffDep = Annotated[StaffUser, Depends(require_roles(Role.admin, Role.staff))]
AdminDep = Annotated[StaffUser, Depends(require_roles(Role.admin))]
