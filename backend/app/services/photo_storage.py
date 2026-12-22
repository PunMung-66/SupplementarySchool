"""Student photos on disk under <data_dir>/photos."""

import secrets
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from ..config import settings
from ..errors import Invalid, TooLarge

MAX_PHOTO_BYTES = 10 * 1024 * 1024


class PhotoStorage:
    def __init__(self, directory: Path | None = None):
        self.directory = Path(directory or settings.photos_dir)

    def save(self, student_id: int, data: bytes, old_name: str | None) -> str:
        if len(data) > MAX_PHOTO_BYTES:
            raise TooLarge("ไฟล์รูปใหญ่เกินไป (สูงสุด 10MB)")
        try:
            img = ImageOps.exif_transpose(Image.open(BytesIO(data))).convert("RGB")
        except Exception:
            raise Invalid("ไฟล์ไม่ใช่รูปภาพที่รองรับ")
        img.thumbnail((800, 800))
        self.directory.mkdir(parents=True, exist_ok=True)
        name = f"{student_id}_{secrets.token_hex(4)}.jpg"
        img.save(self.directory / name, "JPEG", quality=88)
        if old_name and (old := self.path(old_name)):
            old.unlink()
        return name

    def delete(self, name: str | None) -> None:
        if (p := self.path(name)) is not None:
            p.unlink()

    def path(self, name: str | None) -> Path | None:
        if not name:
            return None
        p = self.directory / Path(name).name
        return p if p.exists() else None
