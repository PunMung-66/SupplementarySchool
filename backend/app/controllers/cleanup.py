"""Clean up (admin only): delete finished, fully paid courses for real, after a backup and an Excel copy."""

from fastapi import APIRouter, Response

from ..deps import AdminDep, CleanupServiceDep, NowDep
from ..errors import Invalid
from ..schemas import CleanupCourseOut, CoursePurgeOut, PurgeIn, PurgeOut
from .reports import _xlsx

router = APIRouter(prefix="/api/cleanup", tags=["clean up"])


@router.get("/courses", response_model=list[CleanupCourseOut])
def courses(_: AdminDep, svc: CleanupServiceDep, now: NowDep):
    """Every course: how many students finished and paid in full, and who still holds it (and why)."""
    return svc.status(now)


@router.get("/export.xlsx")
def export(ids: str, _: AdminDep, svc: CleanupServiceDep, now: NowDep):
    """Excel copy of everything deleting these courses would remove (ids=1,2,3)."""
    try:
        course_ids = {int(x) for x in ids.split(",") if x.strip()}
    except ValueError as e:
        raise Invalid("รหัสคอร์สไม่ถูกต้อง") from e
    return _xlsx(svc.export(course_ids, now), f"cleanup_{now:%Y%m%d}.xlsx")


@router.post("/purge", response_model=PurgeOut)
def purge(data: PurgeIn, user: AdminDep, svc: CleanupServiceDep, now: NowDep):
    """Delete the courses (all must be finished and paid in full). Backs up the database and writes an Excel copy
    into data/backups first; past months' report totals are kept in purged_totals."""
    return svc.purge(data, user.id, now)


@router.get("/history", response_model=list[CoursePurgeOut])
def history(_: AdminDep, svc: CleanupServiceDep):
    return svc.history()
