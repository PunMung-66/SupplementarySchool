from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.responses import FileResponse

from ..deps import AdminDep, NowDep, SettingsServiceDep, StaffDep
from ..schemas import SchoolSettingsIn, SchoolSettingsOut, ThemeIn, ThemeOut

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings/theme", response_model=ThemeOut)
def get_theme(svc: SettingsServiceDep):
    """Public (also styles the login page); holds no secrets."""
    return svc.theme()


@router.put("/settings/theme", response_model=ThemeOut)
def set_theme(data: ThemeIn, _: AdminDep, svc: SettingsServiceDep, now: NowDep):
    return svc.set_theme(data, now)


@router.get("/settings/school", response_model=SchoolSettingsOut)
def get_school(_: StaffDep, svc: SettingsServiceDep):
    return svc.school()


@router.put("/settings/school", response_model=SchoolSettingsOut)
def set_school(data: SchoolSettingsIn, _: AdminDep, svc: SettingsServiceDep, now: NowDep):
    """Pay-per-visit price per hour (the default fee of a pay-per-visit check-in = rate x hours)."""
    return svc.set_school(data, now)


@router.get("/settings/logo")
def get_logo(svc: SettingsServiceDep):
    """Public: the school logo (PNG or SVG). 404 when none is uploaded."""
    p = svc.logo.path()
    if p is None:
        raise HTTPException(404, "ยังไม่มีโลโก้")
    media = "image/svg+xml" if p.suffix == ".svg" else "image/png"
    return FileResponse(p, media_type=media, headers={
        "Cache-Control": "public, max-age=31536000",  # the URL changes (?v=) on every upload
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
    })


@router.put("/settings/logo", response_model=ThemeOut)
async def upload_logo(file: UploadFile, _: AdminDep, svc: SettingsServiceDep, now: NowDep):
    """PNG / JPG / SVG, up to 2MB."""
    return svc.set_logo(await file.read(), file.filename or "", now)


@router.delete("/settings/logo", response_model=ThemeOut)
def delete_logo(_: AdminDep, svc: SettingsServiceDep, now: NowDep):
    return svc.delete_logo(now)
