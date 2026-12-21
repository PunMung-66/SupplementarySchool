from fastapi import APIRouter, HTTPException, Response
from sqlmodel import select

from ..auth import COOKIE_NAME, AdminDep, SessionDep, StaffDep, create_token, hash_password, verify_password
from ..config import settings
from ..models import StaffUser
from ..schemas import LoginIn, LoginOut, UserCreate, UserOut, UserUpdate

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/auth/login", response_model=LoginOut)
def login(data: LoginIn, response: Response, session: SessionDep):
    user = session.exec(select(StaffUser).where(StaffUser.username == data.username.strip())).first()
    if user is None or not user.is_active or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง")
    token = create_token(user)
    response.set_cookie(
        COOKIE_NAME, token, httponly=True, samesite="lax", secure=settings.cookie_secure,
        max_age=settings.jwt_expire_minutes * 60,
    )
    return LoginOut(access_token=token, user=UserOut.model_validate(user))


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@router.get("/auth/me", response_model=UserOut)
def me(user: StaffDep):
    return user


@router.get("/users", response_model=list[UserOut])
def list_users(_: AdminDep, session: SessionDep):
    return session.exec(select(StaffUser).order_by(StaffUser.id)).all()


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(data: UserCreate, _: AdminDep, session: SessionDep):
    if session.exec(select(StaffUser).where(StaffUser.username == data.username)).first():
        raise HTTPException(409, "ชื่อผู้ใช้นี้มีอยู่แล้ว")
    user = StaffUser(
        username=data.username, password_hash=hash_password(data.password),
        display_name=data.display_name, role=data.role,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, data: UserUpdate, _: AdminDep, session: SessionDep):
    user = session.get(StaffUser, user_id)
    if user is None:
        raise HTTPException(404, "ไม่พบผู้ใช้")
    for k, v in data.model_dump(exclude_unset=True).items():
        if k == "password":
            user.password_hash = hash_password(v)
        else:
            setattr(user, k, v)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user
