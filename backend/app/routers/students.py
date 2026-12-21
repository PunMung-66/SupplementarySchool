from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response

from ..auth import SessionDep, StaffDep
from ..clock import get_now
from ..models import Student, StudentCard
from ..schemas import CardOut, StudentCreate, StudentOut, StudentUpdate
from ..services import cards as card_svc
from ..services import students as svc

router = APIRouter(prefix="/api", tags=["students"])
NowDep = Annotated[datetime, Depends(get_now)]


def _get(session, student_id: int) -> Student:
    s = session.get(Student, student_id)
    if s is None:
        raise HTTPException(404, "ไม่พบนักเรียน")
    return s


@router.get("/students", response_model=list[StudentOut])
def list_students(_: StaffDep, session: SessionDep, q: str | None = None, status: str | None = None):
    return [svc.student_out(session, s) for s in svc.search_students(session, q, status)]


@router.post("/students", response_model=StudentOut, status_code=201)
def create_student(data: StudentCreate, _: StaffDep, session: SessionDep, now: NowDep):
    s = Student(**data.model_dump(), student_code=svc.next_student_code(session), created_at=now, updated_at=now)
    session.add(s)
    session.commit()
    session.refresh(s)
    return svc.student_out(session, s)


@router.get("/students/{student_id}", response_model=StudentOut)
def get_student(student_id: int, _: StaffDep, session: SessionDep):
    return svc.student_out(session, _get(session, student_id))


@router.patch("/students/{student_id}", response_model=StudentOut)
def update_student(student_id: int, data: StudentUpdate, _: StaffDep, session: SessionDep, now: NowDep):
    s = _get(session, student_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        if k in ("nickname", "first_name", "status") and v is None:
            continue
        if isinstance(v, str):
            v = v.strip() or (None if k not in ("nickname", "first_name") else v)
        setattr(s, k, v)
    s.updated_at = now
    session.add(s)
    session.commit()
    session.refresh(s)
    return svc.student_out(session, s)


@router.post("/students/{student_id}/photo", response_model=StudentOut)
async def upload_photo(student_id: int, _: StaffDep, session: SessionDep, now: NowDep, file: UploadFile = File(...)):
    s = _get(session, student_id)
    s.photo_path = svc.save_photo(s, await file.read())
    s.updated_at = now
    session.add(s)
    session.commit()
    session.refresh(s)
    return svc.student_out(session, s)


@router.get("/students/{student_id}/photo")
def get_photo(student_id: int, _: StaffDep, session: SessionDep):
    p = svc.photo_file(_get(session, student_id))
    if p is None:
        raise HTTPException(404, "ไม่มีรูป")
    return FileResponse(p, media_type="image/jpeg")


# ---------- cards ----------
@router.post("/students/{student_id}/card", response_model=CardOut, status_code=201)
def issue_card(student_id: int, user: StaffDep, session: SessionDep, now: NowDep):
    """Issue a card, or reissue (revokes the previous active card)."""
    return card_svc.issue_card(session, _get(session, student_id), user.id, now)


@router.get("/students/{student_id}/cards", response_model=list[CardOut])
def card_history(student_id: int, _: StaffDep, session: SessionDep):
    from sqlmodel import select
    _get(session, student_id)
    return session.exec(
        select(StudentCard).where(StudentCard.student_id == student_id).order_by(StudentCard.id.desc())
    ).all()


@router.get("/students/{student_id}/card.png")
def card_preview(student_id: int, _: StaffDep, session: SessionDep):
    s = _get(session, student_id)
    card = svc.active_card(session, s.id)
    return Response(card_svc.card_png(s, card.qr_token if card else None), media_type="image/png",
                    headers={"Cache-Control": "no-store"})


@router.get("/cards/pdf")
def cards_pdf(
    user: StaffDep, session: SessionDep, now: NowDep,
    student_ids: Annotated[str, Query(description="comma-separated ids")],
):
    """PDF of cards for the given students. Students without an active card get one issued."""
    try:
        ids = [int(x) for x in student_ids.split(",") if x.strip()]
    except ValueError:
        raise HTTPException(422, "student_ids ไม่ถูกต้อง")
    items = []
    for sid in ids:
        s = _get(session, sid)
        card = svc.active_card(session, s.id) or card_svc.issue_card(session, s, user.id, now)
        items.append((s, card.qr_token))
    return Response(card_svc.cards_pdf(items), media_type="application/pdf",
                    headers={"Content-Disposition": 'inline; filename="student-cards.pdf"'})


@router.get("/students/{student_id}/qr.png")
def qr_png(student_id: int, _: StaffDep, session: SessionDep):
    """QR image of the student's active card (used by the browser card print page)."""
    from io import BytesIO
    s = _get(session, student_id)
    card = svc.active_card(session, s.id)
    if card is None:
        raise HTTPException(404, "นักเรียนยังไม่มีบัตร")
    buf = BytesIO()
    card_svc._qr_image(card.qr_token, 600).save(buf, "PNG")
    return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})
