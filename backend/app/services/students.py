import re
import secrets
from io import BytesIO
from pathlib import Path

from fastapi import HTTPException
from PIL import Image, ImageOps
from sqlmodel import Session, col, or_, select

from ..config import settings
from ..models import Student, StudentCard
from ..schemas import CardOut, StudentOut


def next_student_code(session: Session) -> str:
    prefix = settings.student_code_prefix
    codes = session.exec(
        select(Student.student_code).where(col(Student.student_code).startswith(prefix))
    ).all()
    pattern = re.compile(rf"^{re.escape(prefix)}(\d+)$")
    numbers = [int(m.group(1)) for c in codes if (m := pattern.match(c))]
    return f"{prefix}{(max(numbers, default=0) + 1):04d}"


def active_card(session: Session, student_id: int) -> StudentCard | None:
    return session.exec(
        select(StudentCard).where(
            StudentCard.student_id == student_id, col(StudentCard.revoked_at).is_(None)
        )
    ).first()


def student_out(session: Session, student: Student) -> StudentOut:
    card = active_card(session, student.id)
    out = StudentOut.model_validate(student)
    out.has_photo = bool(student.photo_path)
    if student.photo_path:
        out.photo_url = f"/api/students/{student.id}/photo?v={Path(student.photo_path).stem}"
    out.active_card = CardOut.model_validate(card) if card else None
    return out


def search_students(
    session: Session, q: str | None, status: str | None, limit: int = 500
) -> list[Student]:
    stmt = select(Student)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                col(Student.nickname).ilike(like),
                col(Student.first_name).ilike(like),
                col(Student.last_name).ilike(like),
                col(Student.student_code).ilike(like),
            )
        )
    if status:
        stmt = stmt.where(Student.status == status)
    return list(session.exec(stmt.order_by(Student.student_code).limit(limit)).all())


MAX_PHOTO_BYTES = 10 * 1024 * 1024


def save_photo(student: Student, data: bytes) -> str:
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "ไฟล์รูปใหญ่เกินไป (สูงสุด 10MB)")
    try:
        img = Image.open(BytesIO(data))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception:
        raise HTTPException(400, "ไฟล์ไม่ใช่รูปภาพที่รองรับ")
    img.thumbnail((800, 800))
    photos = settings.photos_dir
    photos.mkdir(parents=True, exist_ok=True)
    name = f"{student.id}_{secrets.token_hex(4)}.jpg"
    img.save(photos / name, "JPEG", quality=88)
    if student.photo_path:
        old = photos / Path(student.photo_path).name
        if old.exists():
            old.unlink()
    return name


def photo_file(student: Student) -> Path | None:
    if not student.photo_path:
        return None
    p = settings.photos_dir / Path(student.photo_path).name
    return p if p.exists() else None
