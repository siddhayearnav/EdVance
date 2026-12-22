"""Fictional documents that look like what applicants really upload: bilingual cards, Hindi
certificates, printed tables, and phone photos of them.

Everything here is invented. The identity numbers are deliberately impossible (no real Aadhaar number
starts with 0 or 1) and the layouts only imitate the wording and positions of real documents.

The degradations are simulations. They are good for finding and preventing regressions, but they
cannot show how accurate the reader is on real paper, real cameras or handwriting.

Needs a Devanagari font (Debian/Ubuntu: fonts-noto-core or fonts-lohit-deva) and Pillow with Raqm.
"""
from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, features

from scripts.generate_sample_documents import _font, admission_lines, income_lines, render_page

_TT = Path("/usr/share/fonts/truetype")
_DEVANAGARI = {
    "sans": [_TT / "noto/NotoSansDevanagari-Regular.ttf", _TT / "lohit-devanagari/Lohit-Devanagari.ttf"],
    "serif": [_TT / "noto/NotoSerifDevanagari-Regular.ttf", _TT / "lohit-devanagari/Lohit-Devanagari.ttf"],
}


def devanagari_available() -> bool:
    return features.check("raqm") and any(p.exists() for p in _DEVANAGARI["sans"])


def _runs(text: str) -> list[tuple[str, bool]]:
    """Split into (text, is_devanagari) runs, because no single installed font covers both scripts well."""
    runs: list[tuple[str, bool]] = []
    for ch in text:
        deva = "\u0900" <= ch <= "\u097f" or (ch in " \u200d\u200c" and bool(runs) and runs[-1][1])
        if runs and runs[-1][1] == deva:
            runs[-1] = (runs[-1][0] + ch, deva)
        else:
            runs.append((ch, deva))
    return runs


def draw_text(d: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, size: int, *, bold: bool = False, family: str = "sans", fill=(15, 15, 15), centre: bool = False) -> None:
    path = next(p for p in _DEVANAGARI[family] if p.exists())
    latin = _TT / "liberation/LiberationSerif-Regular.ttf"
    parts = [(t, ImageFont.truetype(str(path), size) if deva else ImageFont.truetype(str(latin), size) if family == "serif" and latin.exists() else _font(size, bold)) for t, deva in _runs(text)]
    x, y = xy
    if centre:
        x -= int(sum(f.getlength(t) for t, f in parts) / 2)
    for t, f in parts:
        d.text((x, y), t, font=f, fill=fill, anchor="ls")
        x += int(f.getlength(t))


# ---------------------------------------------------------------- documents


@dataclass(frozen=True)
class Person:
    name: str
    name_hi: str
    father: str
    father_hi: str
    dob: str
    pan: str
    aadhaar: str
    marks: tuple[str, str, str, str]  # obtained, maximum, percentage, year
    income: str
    tuition: str
    hostel: str
    other: str
    total: str
    college: str
    course: str
    family: str = "sans"


PEOPLE = {
    # used while developing the reader
    "dev": Person("Aarav Sharma", "आरव शर्मा", "Rajesh Sharma", "राजेश शर्मा", "14/03/2004", "ABCPS1234K", "0000 1111 4821", ("438", "500", "87.60", "2022"),
                  "9,60,000", "8,00,000", "3,20,000", "80,000", "12,00,000", "Northfield Institute of Technology", "B.Tech Computer Science and Engineering"),
    # held out: only used to check the result
    "heldout": Person("Priya Nair", "प्रिया नायर", "Suresh Nair", "सुरेश नायर", "27-11-2005", "QWEPN5678R", "1111 0000 7395", ("412", "600", "68.67", "2023"),
                      "4,35,500", "6,75,000", "1,90,000", "45,000", "9,10,000", "Riverside College of Science", "Bachelor of Science in Physics", family="serif"),
}


def _card(rows: list[tuple[str, int, int, int]], family: str, size=(1400, 880)) -> Image.Image:
    img = Image.new("RGB", size, (226, 236, 244))
    d = ImageDraw.Draw(img)
    d.rectangle([60, 260, 300, 560], fill=(170, 176, 184))  # photo
    d.rectangle([size[0] - 300, 560, size[0] - 80, 780], outline=(90, 90, 90), width=4)  # QR area
    for text, x, y, s in rows:
        draw_text(d, (x, y), text, s, family=family, fill=(20, 24, 40))
    return img


def _page(rows: list[tuple[str, int, int, int] | tuple[str, int, int, int, str]], family: str, size=(1654, 2339)) -> Image.Image:
    img = Image.new("RGB", size, (252, 251, 246))
    d = ImageDraw.Draw(img)
    d.rectangle([60, 60, size[0] - 60, size[1] - 60], outline=(110, 40, 40), width=4)
    for text, x, y, s, *align in rows:
        draw_text(d, (x, y), text, s, family=family, centre=bool(align))
    return img


def pan_bilingual(p: Person) -> Image.Image:
    """Labels sit above their values, as on the real card."""
    return _card([
        ("आयकर विभाग", 90, 110, 46), ("INCOME TAX DEPARTMENT", 90, 170, 38), ("भारत सरकार", 1000, 110, 46), ("GOVT. OF INDIA", 1000, 170, 38),
        ("स्थायी लेखा संख्या कार्ड", 480, 250, 32), ("Permanent Account Number Card", 440, 300, 34), (p.pan, 520, 370, 52),
        ("नाम / Name", 360, 450, 28), (p.name.upper(), 360, 500, 38),
        ("पिता का नाम / Father's Name", 360, 570, 28), (p.father.upper(), 360, 620, 38),
        ("जन्म की तारीख / Date of Birth", 360, 700, 28), (p.dob, 360, 750, 38),
    ], p.family)


def aadhaar_bilingual(p: Person) -> Image.Image:
    """The name has no label at all, as on the real card."""
    return _card([
        ("भारत सरकार", 520, 90, 44), ("Government of India", 500, 145, 38),
        (p.name_hi, 360, 300, 42), (p.name, 360, 355, 38), (f"जन्म तिथि / DOB : {p.dob}", 360, 420, 36), ("महिला / FEMALE" if p.family == "serif" else "पुरुष / MALE", 360, 480, 36),
        (p.aadhaar, 440, 700, 62), ("मेरा आधार, मेरी पहचान", 440, 810, 42),
    ], p.family)


def marksheet_bilingual(p: Person) -> Image.Image:
    mo, mm, pct, yr = p.marks
    rows = [
        ("माध्यमिक शिक्षा बोर्ड", 827, 190, 48, "c"), ("BOARD OF SECONDARY EDUCATION", 827, 255, 42, "c"), ("अंक विवरणिका / STATEMENT OF MARKS", 827, 340, 40, "c"),
        (f"SENIOR SCHOOL CERTIFICATE EXAMINATION, {yr}", 827, 410, 34, "c"),
        ("यह प्रमाणित किया जाता है कि / This is to certify that", 140, 520, 32), (p.name.upper(), 1000, 520, 36),
        ("अनुक्रमांक / Roll No.", 140, 590, 32), ("2207731", 700, 590, 36),
        ("पिता का नाम / Father's Name", 140, 660, 32), (p.father.upper(), 700, 660, 36),
        ("विद्यालय / School", 140, 730, 32), ("GREEN VALLEY SENIOR SECONDARY SCHOOL", 520, 730, 34),
        ("विषय / SUBJECT", 140, 850, 32), ("MAX", 900, 850, 32), ("OBTAINED", 1180, 850, 32),
    ]
    for i, (sub, m) in enumerate([("ENGLISH CORE", 81), ("PHYSICS", 77), ("CHEMISTRY", 74), ("MATHEMATICS", 92), ("COMPUTER SCIENCE", 85)]):
        rows += [(sub, 140, 930 + i * 70, 34), ("100", 910, 930 + i * 70, 34), (str(m), 1220, 930 + i * 70, 34)]
    rows += [
        ("अधिकतम अंक / Maximum Marks", 140, 1370, 32), (mm, 900, 1370, 36), ("प्राप्त अंक / Marks Obtained", 140, 1440, 32), (mo, 900, 1440, 36),
        ("प्रतिशत / Percentage", 140, 1510, 32), (f"{pct}%", 900, 1510, 36), ("परिणाम / Result", 140, 1580, 32), ("PASS", 900, 1580, 36),
        ("परीक्षा नियंत्रक / Controller of Examinations", 760, 1900, 30),
    ]
    return _page(rows, p.family)


def marksheet_hindi(p: Person) -> Image.Image:
    mo, mm, pct, yr = p.marks
    return _page([
        ("माध्यमिक शिक्षा परिषद", 827, 200, 54, "c"), ("अंक पत्र", 827, 290, 50, "c"), (f"इण्टरमीडिएट परीक्षा वर्ष {yr}", 827, 370, 40, "c"),
        (f"परीक्षार्थी का नाम : {p.name_hi}", 140, 520, 40), (f"पिता का नाम : {p.father_hi}", 140, 600, 40), ("अनुक्रमांक : 2207731", 140, 680, 40),
        ("विद्यालय का नाम : ग्रीन वैली इण्टर कॉलेज", 140, 760, 40),
        ("विषय", 140, 880, 38), ("पूर्णांक", 800, 880, 38), ("प्राप्तांक", 1150, 880, 38),
        ("हिन्दी", 140, 960, 38), ("100", 800, 960, 38), ("81", 1150, 960, 38), ("गणित", 140, 1040, 38), ("100", 800, 1040, 38), ("92", 1150, 1040, 38),
        (f"कुल पूर्णांक : {mm}", 140, 1200, 40), (f"कुल प्राप्तांक : {mo}", 140, 1280, 40), (f"प्रतिशत : {pct}%", 140, 1360, 40), ("परीक्षाफल : उत्तीर्ण", 140, 1440, 40),
    ], p.family)


def income_hindi(p: Person) -> Image.Image:
    """The values are inside running text, as on most state certificates."""
    return _page([
        ("कार्यालय तहसीलदार", 827, 200, 48, "c"), ("आय प्रमाण पत्र", 827, 300, 56, "c"),
        ("प्रमाण पत्र क्रमांक : 2026/0044821", 140, 440, 38), ("जारी करने का दिनांक : 02/05/2026", 140, 510, 38),
        (f"प्रमाणित किया जाता है कि श्री {p.father_hi} पुत्र श्री मोहन लाल,", 140, 660, 40), ("निवासी ग्राम झीलपुर, तहसील नगर, जिला मध्यपुर के स्थायी", 140, 740, 40),
        ("निवासी हैं। इनके परिवार की समस्त स्रोतों से", 140, 820, 40), (f"वार्षिक आय रु. {p.income}/- है।", 140, 900, 40),
        ("यह प्रमाण पत्र जारी होने की तिथि से एक वर्ष तक मान्य है।", 140, 1040, 36), ("जारीकर्ता अधिकारी : तहसीलदार", 140, 1300, 38), ("राजस्व विभाग", 140, 1370, 38),
    ], p.family)


def fee_table(p: Person) -> Image.Image:
    """Amounts in a right-hand column far from their labels."""
    rows = [(p.college, 827, 200, 48, "c"), ("FEE STRUCTURE", 827, 290, 46, "c"), (f"Course: {p.course}", 140, 420, 36), ("Academic Year: 2026-27", 140, 490, 36),
            ("Particulars", 140, 620, 36), ("Amount (Rs.)", 1150, 620, 36)]
    for i, (k, v) in enumerate([("Tuition Fee", p.tuition), ("Hostel and Mess Charges", p.hostel), ("Other Fees", p.other), ("Total Fees", p.total)]):
        rows += [(k, 140, 710 + i * 80, 36), (v, 1190, 710 + i * 80, 36)]
    return _page(rows, p.family)


def fee_rupee_sign(p: Person) -> Image.Image:
    rows = [(p.college, 827, 200, 48, "c"), ("FEE STRUCTURE", 827, 290, 46, "c"), (f"Course: {p.course}", 140, 420, 36)]
    for i, (k, v) in enumerate([("Tuition Fee", p.tuition), ("Hostel and Mess Charges", p.hostel), ("Other Fees", p.other), ("Total Fees", p.total)]):
        rows += [(f"{k}:", 140, 620 + i * 80, 36), (f"₹{v}", 760, 620 + i * 80, 36)]
    return _page(rows, p.family)


def income_hindi_digits(p: Person) -> Image.Image:
    """Hindi numerals throughout."""
    hi = str.maketrans("0123456789", "०१२३४५६७८९")
    return _page([
        ("आय प्रमाण पत्र", 827, 260, 56, "c"), ("प्रमाण पत्र संख्या : ४४८२१".translate(hi), 140, 400, 38), ("दिनांक : 02/05/2026".translate(hi), 1000, 400, 38),
        (f"प्रमाणित किया जाता है कि श्री {p.father_hi} निवासी ग्राम झीलपुर की", 140, 560, 40), (f"वार्षिक आय रु. {p.income}/- है।".translate(hi), 140, 640, 40),
        ("तहसीलदार", 1100, 1000, 40), ("राजस्व विभाग", 1100, 1070, 38),
    ], p.family)


def admission_english(p: Person) -> Image.Image:
    return render_page("OFFER OF ADMISSION", admission_lines({"name": p.name, "college": p.college, "university": "State Technical University", "course": p.course, "duration": "4 Years"}), subtitle=p.college)


def income_english(p: Person) -> Image.Image:
    return render_page("INCOME CERTIFICATE", income_lines({"father": p.father, "address": "12 Lakeview Road, Pune", "income": f"Rs. {p.income}"}), subtitle="Office of the Tehsildar, Pune City")


def _iso(dob: str) -> str:
    d, m, y = dob.replace("-", "/").split("/")
    return f"{y}-{m}-{d}"


def _amt(v: str) -> str:
    return v.replace(",", "") + ".00"


@dataclass(frozen=True)
class Sample:
    doc_type: str
    render: Callable[[Person], Image.Image]
    expected: Callable[[Person], dict[str, str]]


SAMPLES: dict[str, Sample] = {
    "pan_bilingual": Sample("pan_card", pan_bilingual, lambda p: {"name": p.name.upper(), "date_of_birth": _iso(p.dob), "document_number": p.pan, "father_name": p.father.upper()}),
    "aadhaar_bilingual": Sample("aadhaar", aadhaar_bilingual, lambda p: {"name": p.name.upper(), "date_of_birth": _iso(p.dob), "document_number": "XXXXXXXX" + p.aadhaar[-4:]}),
    "marksheet_bilingual": Sample("marksheet", marksheet_bilingual, lambda p: {"student_name": p.name.upper(), "marks_obtained": p.marks[0] + ".00", "max_marks": p.marks[1] + ".00", "percentage": p.marks[2], "passing_year": p.marks[3]}),
    "marksheet_hindi": Sample("marksheet", marksheet_hindi, lambda p: {"student_name": p.name_hi, "marks_obtained": p.marks[0] + ".00", "max_marks": p.marks[1] + ".00", "percentage": p.marks[2], "passing_year": p.marks[3]}),
    "income_hindi": Sample("income_certificate", income_hindi, lambda p: {"holder_name": p.father_hi, "annual_income": _amt(p.income), "certificate_date": "2026-05-02"}),
    "income_english": Sample("income_certificate", income_english, lambda p: {"holder_name": p.father.upper(), "annual_income": _amt(p.income), "certificate_date": "2026-05-02"}),
    "fee_table": Sample("fee_structure", fee_table, lambda p: {"tuition_fee": _amt(p.tuition), "hostel_fee": _amt(p.hostel), "other_fees": _amt(p.other), "total_expenses": _amt(p.total)}),
    "fee_rupee_sign": Sample("fee_structure", fee_rupee_sign, lambda p: {"tuition_fee": _amt(p.tuition), "hostel_fee": _amt(p.hostel), "other_fees": _amt(p.other), "total_expenses": _amt(p.total)}),
    "income_hindi_digits": Sample("income_certificate", income_hindi_digits, lambda p: {"holder_name": p.father_hi, "annual_income": _amt(p.income), "certificate_date": "2026-05-02"}),
    "admission_english": Sample("admission_letter", admission_english, lambda p: {"student_name": p.name.upper(), "college": p.college, "course": p.course, "course_duration_months": "48"}),
}


# ---------------------------------------------------------------- how the document was captured


def _light(shape: tuple[int, int], rng: np.random.Generator, darkest: float, shadow: bool) -> np.ndarray:
    """A smooth lighting map (0..1), built at 1/8 size because it has no fine detail."""
    h, w = shape[0] // 8, shape[1] // 8
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    a = rng.uniform(0, 2 * np.pi)
    g = (np.cos(a) * xx / w + np.sin(a) * yy / h)
    g = (g - g.min()) / (g.max() - g.min())
    m = darkest + (1 - darkest) * g
    if shadow:  # the hand or phone holding the camera
        mask = np.ones((h, w), np.float32)
        x0 = int(w * rng.uniform(0.35, 0.65))
        cv2.fillPoly(mask, [np.array([[x0, 0], [w, 0], [w, h], [int(x0 + w * rng.uniform(-0.2, 0.2)), h]])], 0.55)
        m *= cv2.GaussianBlur(mask, (0, 0), 6)
    return cv2.resize(m, (shape[1], shape[0]), interpolation=cv2.INTER_LINEAR)


def _photo(page: np.ndarray, rng: np.random.Generator, *, tilt: float, turn: float, darkest: float, shadow: bool, blur: float, noise: float) -> np.ndarray:
    """Photograph `page` lying on a wooden table: perspective, background, uneven light, soft focus, sensor noise."""
    ph, pw = page.shape[:2]
    H, W = (3200, 2400) if ph > pw else (2400, 3200)
    scale = 0.80 * min(W / pw, H / ph)
    grain = np.clip(rng.normal(0, 9, (H // 4, 1)), -25, 25)
    table = np.clip(np.array([[[70, 105, 145]]], np.float32) + grain[..., None], 0, 255).astype(np.uint8)
    out = cv2.resize(table, (W, H), interpolation=cv2.INTER_LINEAR)
    c = np.array([[-pw / 2, -ph / 2], [pw / 2, -ph / 2], [pw / 2, ph / 2], [-pw / 2, ph / 2]], np.float32) * scale
    t = np.deg2rad(turn)
    c = c @ np.array([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]], np.float32)
    c += rng.uniform(-tilt, tilt, (4, 2)).astype(np.float32) * min(W, H) + np.array([W / 2, H / 2], np.float32)
    m = cv2.getPerspectiveTransform(np.array([[0, 0], [pw, 0], [pw, ph], [0, ph]], np.float32), c.astype(np.float32))
    cv2.warpPerspective(page, m, (W, H), dst=out, flags=cv2.INTER_AREA, borderMode=cv2.BORDER_TRANSPARENT)
    if blur:
        out = cv2.GaussianBlur(out, (0, 0), blur)
    light = (_light((H, W), rng, darkest, shadow) * 255).astype(np.uint8)
    out = cv2.multiply(out, cv2.merge([light] * 3), scale=1 / 255)
    if noise:
        n = np.empty_like(out, dtype=np.int8)
        cv2.randn(n, 0, noise)
        out = cv2.add(out, n, dtype=cv2.CV_8U)
    return out


def _jpg(img: np.ndarray, quality: int, exif_orientation: int | None = None) -> bytes:
    buf = io.BytesIO()
    pil = Image.fromarray(img[:, :, ::-1])
    if exif_orientation:
        exif = Image.Exif()
        exif[0x0112] = exif_orientation
        pil.save(buf, "JPEG", quality=quality, exif=exif)
    else:
        pil.save(buf, "JPEG", quality=quality)
    return buf.getvalue()


_GOOD = dict(tilt=0.015, turn=1.5, darkest=0.8, shadow=False, blur=0.8, noise=3)
_POOR = dict(tilt=0.035, turn=-4, darkest=0.55, shadow=True, blur=1.2, noise=7)

CAPTURES = ["flat", "crooked_scan", "photo", "photo_shadow", "photo_exif_sideways", "photo_sideways", "photo_upside_down", "messaging_app"]


def capture(page: Image.Image, how: str, seed: int = 1) -> bytes:
    """Return JPEG bytes of `page` as captured in the given way."""
    rng = np.random.default_rng(seed)
    cv2.setRNGSeed(seed)
    img = np.asarray(page.convert("RGB"))[:, :, ::-1].copy()
    if how == "flat":
        return _jpg(img, 90)
    if how == "crooked_scan":
        h, w = img.shape[:2]
        m = cv2.getRotationMatrix2D((w / 2, h / 2), float(rng.uniform(2, 5)) * (1 if seed % 2 else -1), 0.94)
        out = cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_AREA, borderValue=(238, 238, 238))
        return _jpg(cv2.GaussianBlur(out, (0, 0), 0.7), 75)
    if how == "photo_shadow":
        return _jpg(_photo(img, rng, **_POOR), 80)
    good = _photo(img, rng, **_GOOD)
    if how == "photo":
        return _jpg(good, 85)
    if how == "photo_exif_sideways":  # what most phones store: turned pixels plus a "rotate me" tag
        return _jpg(cv2.rotate(good, cv2.ROTATE_90_COUNTERCLOCKWISE), 85, exif_orientation=6)
    if how == "photo_sideways":
        return _jpg(cv2.rotate(good, cv2.ROTATE_90_CLOCKWISE), 85)
    if how == "photo_upside_down":
        return _jpg(cv2.rotate(good, cv2.ROTATE_180), 85)
    if how == "messaging_app":
        s = 1600 / max(good.shape[:2])
        return _jpg(cv2.resize(good, None, fx=s, fy=s, interpolation=cv2.INTER_AREA), 50)
    raise ValueError(how)
