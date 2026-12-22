from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response

from ..deps import CardServiceDep, NowDep, PaymentServiceDep, QuotaServiceDep, StaffDep, StudentServiceDep
from ..schemas import CardOut, StudentCreate, StudentOut, StudentPageOut, StudentUpdate

router = APIRouter(prefix="/api", tags=["students"])
NO_STORE = {"Cache-Control": "no-store"}


@router.get("/students", response_model=list[StudentOut])
def list_students(_: StaffDep, svc: StudentServiceDep, q: str | None = None, status: str | None = None):
    return [svc.to_out(s) for s in svc.search(q, status)]


@router.get("/students/page", response_model=StudentPageOut)
def page_students(_: StaffDep, svc: StudentServiceDep, q: str | None = None, status: str | None = None,
                  page: Annotated[int, Query(ge=1)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 20):
    """Students list with pagination (search covers all pages)."""
    items, total = svc.students.page(q, status, (page - 1) * page_size, page_size)
    return StudentPageOut(items=[svc.to_out(s) for s in items], total=total, page=page, page_size=page_size)


@router.post("/students", response_model=StudentOut, status_code=201)
def create_student(data: StudentCreate, user: StaffDep, svc: StudentServiceDep, quota: QuotaServiceDep, now: NowDep):
    """Create a student; optionally sell the chosen courses right away (or add them later on the student page)."""
    for p in data.packages:  # check every course before writing anything
        quota.check_sellable(p.course_id)
    s = svc.create(data, now)
    for p in data.packages:
        quota.sell(s.id, p, user.id, now)
    return svc.to_out(s)


@router.get("/students/{student_id}", response_model=StudentOut)
def get_student(student_id: int, _: StaffDep, svc: StudentServiceDep):
    return svc.to_out(svc.get(student_id))


@router.delete("/students/{student_id}", response_model=StudentOut)
def delete_student(student_id: int, _: StaffDep, svc: StudentServiceDep, pay: PaymentServiceDep, now: NowDep):
    """Delete (archive) a student: gone from lists and check-in, records kept. Refused while money is owed."""
    st = svc.get(student_id)
    owed = sum(r.outstanding for r in pay.board(now, True, st.student_code) if r.student_id == st.id)
    return svc.to_out(svc.archive(student_id, owed, now))


@router.patch("/students/{student_id}", response_model=StudentOut)
def update_student(student_id: int, data: StudentUpdate, _: StaffDep, svc: StudentServiceDep, now: NowDep):
    return svc.to_out(svc.update(student_id, data, now))


@router.post("/students/{student_id}/photo", response_model=StudentOut)
async def upload_photo(student_id: int, _: StaffDep, svc: StudentServiceDep, now: NowDep, file: UploadFile = File(...)):
    return svc.to_out(svc.set_photo(student_id, await file.read(), now))


@router.delete("/students/{student_id}/photo", response_model=StudentOut)
def delete_photo(student_id: int, _: StaffDep, svc: StudentServiceDep, now: NowDep):
    return svc.to_out(svc.delete_photo(student_id, now))


@router.get("/students/{student_id}/photo")
def get_photo(student_id: int, _: StaffDep, svc: StudentServiceDep):
    return FileResponse(svc.photo_file(student_id), media_type="image/jpeg")


# ---------- cards ----------
@router.post("/students/{student_id}/card", response_model=CardOut, status_code=201)
def issue_card(student_id: int, user: StaffDep, cards: CardServiceDep, now: NowDep):
    """Issue a card, or reissue (revokes the previous active card)."""
    return cards.issue(student_id, user.id, now)


@router.get("/students/{student_id}/cards", response_model=list[CardOut])
def card_history(student_id: int, _: StaffDep, cards: CardServiceDep):
    return cards.history(student_id)


@router.get("/students/{student_id}/card.png")
def card_preview(student_id: int, _: StaffDep, cards: CardServiceDep):
    return Response(cards.preview_png(student_id), media_type="image/png", headers=NO_STORE)


@router.get("/students/{student_id}/qr.png")
def qr_png(student_id: int, _: StaffDep, cards: CardServiceDep):
    """QR image of the student's active card (used by the browser card print page)."""
    return Response(cards.qr_png(student_id), media_type="image/png", headers=NO_STORE)


@router.get("/cards/pdf")
def cards_pdf(user: StaffDep, cards: CardServiceDep, now: NowDep,
              student_ids: Annotated[str, Query(description="comma-separated ids")]):
    """PDF of cards (A4, 2x5). Students without an active card get one issued."""
    try:
        ids = [int(x) for x in student_ids.split(",") if x.strip()]
    except ValueError:
        raise HTTPException(422, "student_ids ไม่ถูกต้อง")
    return Response(cards.pdf(ids, user.id, now), media_type="application/pdf",
                    headers={"Content-Disposition": 'inline; filename="student-cards.pdf"'})
