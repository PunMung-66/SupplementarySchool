from fastapi import APIRouter, Response

from ..config import settings
from ..deps import AdminDep, AuthServiceDep, TimetableUserDep
from ..schemas import LoginIn, LoginOut, UserCreate, UserOut, UserUpdate
from ..security import COOKIE_NAME, create_token

from ..services.search import search

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/auth/login", response_model=LoginOut)
def login(data: LoginIn, response: Response, svc: AuthServiceDep):
    user = svc.authenticate(data.username, data.password)
    token = create_token(user)
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax", secure=settings.cookie_secure,
                        max_age=settings.jwt_expire_minutes * 60)
    return LoginOut(access_token=token, user=UserOut.model_validate(user))


@router.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@router.get("/auth/me", response_model=UserOut)
def me(user: TimetableUserDep):
    return user


@router.get("/users", response_model=list[UserOut])
def list_users(_: AdminDep, svc: AuthServiceDep, q: str | None = None):
    return search(svc.list_users(), q, "username", "display_name", "role")


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(data: UserCreate, _: AdminDep, svc: AuthServiceDep):
    return svc.create_user(data)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, data: UserUpdate, _: AdminDep, svc: AuthServiceDep):
    return svc.update_user(user_id, data)
