"""The school logo uploaded by the owner, stored as <data_dir>/logo.png (or logo.svg).

PNG / JPG / WebP are converted to a PNG (max 600 px, transparency kept). SVG is kept as text after a
basic safety check; cards are printed by the server, which can't draw SVG, so cards fall back to the
school name for an SVG logo. No logo = the school name is shown instead (there is no dummy logo).
"""
from io import BytesIO
from pathlib import Path

from PIL import Image

from ..config import settings
from ..errors import Invalid, TooLarge

MAX_LOGO_BYTES = 2 * 1024 * 1024
NAMES = ("logo.png", "logo.svg")


class LogoStorage:
    def __init__(self, directory: Path | None = None):
        self.directory = Path(directory or settings.data_dir)

    def path(self) -> Path | None:
        for n in NAMES:
            if (p := self.directory / n).exists():
                return p
        return None

    def raster_path(self) -> Path | None:
        """A logo the card printer can draw (PNG only)."""
        p = self.directory / "logo.png"
        return p if p.exists() else None

    def save(self, data: bytes, filename: str) -> Path:
        if len(data) > MAX_LOGO_BYTES:
            raise TooLarge("ไฟล์โลโก้ใหญ่เกินไป (สูงสุด 2MB)")
        self.directory.mkdir(parents=True, exist_ok=True)
        head = data.lstrip()[:200].lower()
        if filename.lower().endswith(".svg") or head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in data[:2000].lower()):
            text = data.decode("utf-8", errors="replace")
            low = text.lower()
            if "<svg" not in low:
                raise Invalid("ไฟล์ SVG ไม่ถูกต้อง")
            if "<script" in low or "javascript:" in low or _has_handler(low):
                raise Invalid("ไฟล์ SVG มีสคริปต์ ใช้ไม่ได้")
            self.delete()
            out = self.directory / "logo.svg"
            out.write_text(text, encoding="utf-8")
            return out
        try:
            img = Image.open(BytesIO(data))
            img.load()
        except Exception:
            raise Invalid("รองรับเฉพาะไฟล์ PNG, JPG หรือ SVG")
        img = img.convert("RGBA")
        img.thumbnail((600, 600))
        self.delete()
        out = self.directory / "logo.png"
        img.save(out, "PNG")
        return out

    def delete(self) -> bool:
        removed = False
        for n in NAMES:
            if (p := self.directory / n).exists():
                p.unlink()
                removed = True
        return removed


def _has_handler(svg: str) -> bool:
    """True if any tag carries an on...= event attribute (onload=, onclick=, ...)."""
    import re
    return re.search(r"<[^>]*\son[a-z]+\s*=", svg) is not None
