"""Pure rendering of student cards (no DB access): QR image, PNG card, A4 PDF sheet."""

from functools import lru_cache
from io import BytesIO
from pathlib import Path

import qrcode
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from ..config import settings
from ..models import Student
from .logo_storage import LogoStorage

# ID-1 / credit card size
CARD_W_MM, CARD_H_MM = 85.6, 54.0
DPI = 300
CARD_W_PX = round(CARD_W_MM / 25.4 * DPI)  # 1011
CARD_H_PX = round(CARD_H_MM / 25.4 * DPI)  # 638

PRIMARY = (30, 64, 175)
ACCENT = (236, 72, 153)


# ---------------- rendering ----------------
_REGULAR_CANDIDATES = [
    "C:/Windows/Fonts/LeelawUI.ttf",
    "C:/Windows/Fonts/tahoma.ttf",
    # Linux: Garuda first - it has Thai AND Latin (Noto Sans Thai has no A-Z / 0-9, so "KM-0001" would be boxes)
    "/usr/share/fonts/truetype/tlwg/Garuda.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansThai-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansThai-Regular.ttf",
    "/usr/share/fonts/noto/NotoSansThai-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
_BOLD_CANDIDATES = [
    "C:/Windows/Fonts/LeelaUIb.ttf",
    "C:/Windows/Fonts/tahomabd.ttf",
    # Linux: Garuda first - it has Thai AND Latin (Noto Sans Thai has no A-Z / 0-9, so "KM-0001" would be boxes)
    "/usr/share/fonts/truetype/tlwg/Garuda-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansThai-Bold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansThai-Bold.ttf",
    "/usr/share/fonts/noto/NotoSansThai-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def _find_font(configured: str, candidates: list[str]) -> str | None:
    for p in [configured, *candidates]:
        if p and Path(p).exists():
            return p
    return None


@lru_cache(maxsize=32)
def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = (
        _find_font(settings.card_font_bold_path, _BOLD_CANDIDATES)
        if bold
        else _find_font(settings.card_font_path, _REGULAR_CANDIDATES)
    )
    if path:
        return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def qr_image(token: str, size: int) -> Image.Image:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=2, box_size=10)
    qr.add_data(token)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    return img.resize((size, size), Image.NEAREST)


def _fit_text(draw: ImageDraw.ImageDraw, text: str, max_w: int, size: int, bold: bool):
    while size > 14:
        f = _font(size, bold)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 2
    return _font(size, bold)


def render_card(student: Student, token: str | None, photo: Path | None = None) -> Image.Image:
    W, H = CARD_W_PX, CARD_H_PX
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)

    # header band
    header_h = 120
    d.rectangle([0, 0, W, header_h], fill=PRIMARY)
    d.rectangle([0, header_h, W, header_h + 10], fill=ACCENT)
    logo_box = (24, 15, 24 + 90, 15 + 90)
    logo = None
    logo_path = LogoStorage().raster_path() or (Path(settings.card_logo_path) if settings.card_logo_path else None)
    if logo_path and logo_path.exists():
        try:
            logo = Image.open(logo_path).convert("RGBA")
        except Exception:
            logo = None
    text_x = 136
    if logo:
        # round logo: crop to a centred square, then a circular mask
        logo = ImageOps.fit(logo, (90 * 4, 90 * 4), Image.LANCZOS)
        mask = Image.new("L", logo.size, 0)
        ImageDraw.Draw(mask).ellipse([0, 0, logo.size[0] - 1, logo.size[1] - 1], fill=255)
        mask = ImageChops.multiply(mask, logo.getchannel("A"))
        logo.putalpha(mask)
        logo = logo.resize((90, 90), Image.LANCZOS)
        img.paste(logo, logo_box[:2], logo)
    else:
        text_x = 32  # no logo uploaded: just the school name, no placeholder
    d.text((text_x, 38), settings.school_name, font=_fit_text(d, settings.school_name, W - text_x - 24, 40, True),
           fill="white", anchor="lm")
    d.text((text_x, 88), "บัตรประจำตัวนักเรียน  STUDENT CARD", font=_font(24), fill=(219, 234, 254), anchor="lm")

    # photo
    px, py, pw, ph = 36, 160, 270, 340
    if photo:
        try:
            p = ImageOps.fit(Image.open(photo).convert("RGB"), (pw, ph))
            img.paste(p, (px, py))
        except Exception:
            photo = None
    if not photo:
        d.rectangle([px, py, px + pw, py + ph], fill=(241, 245, 249))
        d.text((px + pw / 2, py + ph / 2), "รูปถ่าย", font=_font(32), fill=(148, 163, 184), anchor="mm")
    d.rectangle([px, py, px + pw, py + ph], outline=(203, 213, 225), width=3)

    # text block
    tx = px + pw + 30
    qr_size = 300
    text_w = W - tx - qr_size - 40
    d.text((tx, 175), "ชื่อเล่น", font=_font(24), fill=(100, 116, 139))
    d.text((tx, 205), student.nickname, font=_fit_text(d, student.nickname, text_w, 72, True), fill=(15, 23, 42))
    full = f"{student.first_name} {student.last_name or ''}".strip()
    d.text((tx, 320), "ชื่อ-นามสกุล", font=_font(24), fill=(100, 116, 139))
    d.text((tx, 352), full, font=_fit_text(d, full, text_w, 34, False), fill=(15, 23, 42))
    d.text((tx, 425), "รหัสนักเรียน", font=_font(24), fill=(100, 116, 139))
    d.text((tx, 455), student.student_code, font=_font(42, True), fill=PRIMARY)

    # QR
    qx, qy = W - qr_size - 30, 165
    if token:
        img.paste(qr_image(token, qr_size), (qx, qy))
    else:
        d.rectangle([qx, qy, qx + qr_size, qy + qr_size], outline=(203, 213, 225), width=3)
        d.text((qx + qr_size / 2, qy + qr_size / 2), "ยังไม่ออกบัตร", font=_font(28), fill=(148, 163, 184), anchor="mm")
    d.text((qx + qr_size / 2, qy + qr_size + 22), "สแกนเพื่อเช็คชื่อ", font=_font(22), fill=(100, 116, 139), anchor="mm")

    # footer
    d.rectangle([0, H - 26, W, H], fill=PRIMARY)
    # rounded-corner guide (light) for cutting
    d.rounded_rectangle([0, 0, W - 1, H - 1], radius=36, outline=(226, 232, 240), width=2)
    return img


def card_png(student: Student, token: str | None, photo: Path | None = None) -> bytes:
    buf = BytesIO()
    render_card(student, token, photo).save(buf, "PNG", dpi=(DPI, DPI))
    return buf.getvalue()


def qr_png(token: str, size: int = 600) -> bytes:
    buf = BytesIO()
    qr_image(token, size).save(buf, "PNG")
    return buf.getvalue()


def cards_pdf(items: list[tuple[Student, str, Path | None]]) -> bytes:
    """A4 sheet, 2 columns x 5 rows of credit-card-size cards with cut gaps."""
    buf = BytesIO()
    page_w, page_h = A4
    cols, rows = 2, 5
    gap_x, gap_y = 6 * mm, 2.5 * mm
    cw, ch = CARD_W_MM * mm, CARD_H_MM * mm
    margin_x = (page_w - cols * cw - (cols - 1) * gap_x) / 2
    margin_y = (page_h - rows * ch - (rows - 1) * gap_y) / 2
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle("Student cards")
    per_page = cols * rows
    for i, (student, token, photo) in enumerate(items):
        if i and i % per_page == 0:
            c.showPage()
        slot = i % per_page
        r, col_ = divmod(slot, cols)
        x = margin_x + col_ * (cw + gap_x)
        y = page_h - margin_y - (r + 1) * ch - r * gap_y
        png = BytesIO()
        render_card(student, token, photo).save(png, "PNG")
        png.seek(0)
        c.drawImage(ImageReader(png), x, y, width=cw, height=ch)
        c.setStrokeColorRGB(0.8, 0.8, 0.8)
        c.setLineWidth(0.3)
        c.rect(x, y, cw, ch)
    if not items:
        c.drawString(72, page_h - 72, "No cards")
    c.save()
    return buf.getvalue()
