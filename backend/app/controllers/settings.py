from fastapi import APIRouter

from ..deps import AdminDep, NowDep, SettingsServiceDep
from ..schemas import ThemeIn, ThemeOut

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings/theme", response_model=ThemeOut)
def get_theme(svc: SettingsServiceDep):
    """Public (also styles the login page); holds no secrets."""
    return svc.theme()


@router.put("/settings/theme", response_model=ThemeOut)
def set_theme(data: ThemeIn, _: AdminDep, svc: SettingsServiceDep, now: NowDep):
    return svc.set_theme(data, now)
