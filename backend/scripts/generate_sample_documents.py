"""Generate SYNTHETIC sample documents for development and tests.

All people, numbers and institutions here are fictional. No real student data is used.

Usage:
    python scripts/generate_sample_documents.py [output_dir]

Produces two scenarios:
  clean/       documents consistent with the demo application (expected QC: PASS)
  discrepant/  same student with deliberate problems (name/DOB/income mismatch, a document
               uploaded under the wrong category, missing fee structure) (expected QC: REVIEW/INCOMPLETE)
Images (PNG/JPG) exercise the OCR path; PDFs exercise both the text-layer path and the
scanned-PDF (rasterised) OCR path.
"""
from __future__ import annotations

import io
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_DIR = Path("/usr/share/fonts/truetype")
_FONT_CANDIDATES = [
    FONT_DIR / "dejavu/DejaVuSans.ttf",
    FONT_DIR / "liberation/LiberationSans-Regular.ttf",
    Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
    Path("C:/Windows/Fonts/arial.ttf"),
]
_BOLD_CANDIDATES = [FONT_DIR / "dejavu/DejaVuSans-Bold.ttf", FONT_DIR / "liberation/LiberationSans-Bold.ttf"]


def _font(size: int, bold: bool = False):
    for p in (_BOLD_CANDIDATES if bold else []) + _FONT_CANDIDATES:
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default(size)


DEMO = {
    "name": "Aarav Sharma",
    "dob": "14/03/2004",
    "father": "Rajesh Sharma",
    "pan": "ABCPS1234K",
    "aadhaar": "XXXX XXXX 4821",
    "address": "12 Lakeview Road, Pune, Maharashtra 411001",
    "college": "Northfield Institute of Technology",
    "university": "State Technical University",
    "course": "B.Tech Computer Science and Engineering",
    "duration": "4 Years",
    "tuition": "Rs. 8,00,000",
    "hostel": "Rs. 3,20,000",
    "other": "Rs. 80,000",
    "total": "Rs. 12,00,000",
    "income": "Rs. 9,60,000",
    "marks": ("438", "500", "87.60", "2022"),
}


def render_page(title: str, lines: list[str], *, subtitle: str | None = None, width: int = 1654, height: int = 2339, noise: bool = False, rotate: float = 0.0) -> Image.Image:
    """Render an A4 page at ~200 DPI."""
    img = Image.new("RGB", (width, height), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([60, 60, width - 60, height - 60], outline=(40, 40, 90), width=4)
    d.text((width // 2, 170), title, font=_font(56, bold=True), fill=(20, 20, 60), anchor="mm")
    y = 250
    if subtitle:
        d.text((width // 2, y), subtitle, font=_font(36), fill=(50, 50, 50), anchor="mm")
        y += 90
    d.line([120, y, width - 120, y], fill=(40, 40, 90), width=3)
    y += 70
    body = _font(38)
    for line in lines:
        if line == "":
            y += 30
            continue
        d.text((140, y), line, font=body, fill=(15, 15, 15))
        y += 66
    if noise:
        rnd = random.Random(7)
        px = img.load()
        for _ in range(width * height // 300):
            x, yy = rnd.randrange(width), rnd.randrange(height)
            px[x, yy] = (rnd.randrange(150, 230),) * 3
        img = img.filter(ImageFilter.GaussianBlur(0.6))
    if rotate:
        img = img.rotate(rotate, expand=False, fillcolor="white", resample=Image.BICUBIC)
    return img


def card(title: str, lines: list[str], size=(1400, 880)) -> Image.Image:
    img = Image.new("RGB", size, (245, 247, 252))
    d = ImageDraw.Draw(img)
    d.rectangle([20, 20, size[0] - 20, size[1] - 20], outline=(30, 60, 120), width=5)
    d.text((size[0] // 2, 90), title, font=_font(48, bold=True), fill=(20, 40, 90), anchor="mm")
    d.rectangle([60, 170, 330, 520], outline=(120, 120, 120), width=3)
    d.text((195, 345), "PHOTO", font=_font(34), fill=(150, 150, 150), anchor="mm")
    y = 180
    for line in lines:
        d.text((380, y), line, font=_font(38), fill=(10, 10, 10))
        y += 70
    return img


def to_png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def to_jpg(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def image_pdf(img: Image.Image) -> bytes:
    """A 'scanned' PDF: an image with no text layer (forces the OCR path)."""
    buf = io.BytesIO()
    img.save(buf, "PDF", resolution=200)
    return buf.getvalue()


def text_pdf(title: str, lines: list[str], *, producer: str = "EDVANCE Synthetic Generator", subtitle: str | None = None) -> bytes:
    """A digital PDF with a real text layer."""
    import pymupdf as fitz

    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((60, 80), title, fontsize=18, fontname="helv")
    y = 110
    if subtitle:
        page.insert_text((60, y), subtitle, fontsize=12, fontname="helv")
        y += 30
    for line in lines:
        y += 22 if line else 12
        if line:
            page.insert_text((60, y), line, fontsize=12, fontname="helv")
    doc.set_metadata({"producer": producer, "creator": producer, "title": title})
    data = doc.tobytes()
    doc.close()
    return data


# ---------------------------------------------------------------- document builders


def pan_card(p: dict) -> Image.Image:
    return card("INCOME TAX DEPARTMENT", [
        "GOVT. OF INDIA",
        "Permanent Account Number",
        f"PAN: {p['pan']}",
        f"Name: {p['name'].upper()}",
        f"Father's Name: {p['father'].upper()}",
        f"Date of Birth: {p['dob']}",
    ])


def aadhaar(p: dict) -> Image.Image:
    return card("Government of India", [
        "Unique Identification Authority of India",
        f"Name: {p['name']}",
        f"DOB: {p['dob']}",
        "Gender: Male",
        f"Aadhaar No: {p['aadhaar']}",
    ])


def marksheet_lines(p: dict) -> list[str]:
    mo, mm, pct, yr = p["marks"]
    return [
        "Higher Secondary Certificate Examination",
        "",
        f"Candidate Name: {p['name'].upper()}",
        "Roll Number: 2207731",
        "School Name: Green Valley Senior Secondary School",
        "Board: State Board of Higher Secondary Education",
        "Examination: Higher Secondary (Class XII)",
        f"Year of Passing: {yr}",
        "",
        "Subject              Max   Obtained",
        "English              100   86",
        "Physics              100   88",
        "Chemistry            100   84",
        "Mathematics          100   95",
        "Computer Science     100   85",
        "",
        f"Total Marks Obtained: {mo}",
        f"Maximum Marks: {mm}",
        f"Percentage: {pct}%",
        "Result: PASS",
    ]


def admission_lines(p: dict, status: str = "confirmed") -> list[str]:
    status_line = "Your admission is confirmed for the programme below." if status == "confirmed" else "You have been provisionally admitted subject to document verification."
    return [
        "Date: 15/06/2026",
        f"Student Name: {p['name']}",
        "",
        "Dear Student,",
        "We are pleased to inform you that you have been selected for admission.",
        status_line,
        "",
        f"College: {p['college']}",
        f"University: {p['university']}",
        f"Course: {p['course']}",
        f"Course Duration: {p['duration']}",
        "Academic Year: 2026-27",
        "Commencement Date: 01/08/2026",
        "",
        "Registrar, Admissions Office",
    ]


def fee_lines(p: dict) -> list[str]:
    return [
        f"Institution: {p['college']}",
        f"Course: {p['course']}",
        "Academic Session: 2026-30",
        "",
        f"Tuition Fee (total): {p['tuition']}",
        f"Hostel and Mess Charges: {p['hostel']}",
        f"Other Fees: {p['other']}",
        f"Total Estimated Expenses: {p['total']}",
        "",
        "All amounts are for the full course duration.",
    ]


def income_lines(p: dict) -> list[str]:
    return [
        "Certificate No: IC/2026/PN/44821",
        "Date: 02/05/2026",
        "",
        "This is to certify that",
        f"Name: {p['father']}",
        f"resident of {p['address']}",
        f"Annual Income from all sources: {p['income']}",
        "",
        "Issuing Authority: Tehsildar, Pune City",
        "Revenue Department, Government of Maharashtra",
    ]


def generate(out: Path) -> dict[str, list[Path]]:
    out.mkdir(parents=True, exist_ok=True)
    produced: dict[str, list[Path]] = {}

    # ---------------- clean scenario
    c = out / "clean"
    c.mkdir(exist_ok=True)
    files = {
        "pan_card.png": to_png(pan_card(DEMO)),
        "aadhaar.jpg": to_jpg(aadhaar(DEMO)),
        "marksheet_class12.png": to_png(render_page("STATEMENT OF MARKS", marksheet_lines(DEMO), subtitle="State Board of Higher Secondary Education", noise=True, rotate=1.2)),
        "admission_letter.pdf": text_pdf("OFFER OF ADMISSION", admission_lines(DEMO), subtitle=DEMO["college"]),
        "fee_structure.pdf": image_pdf(render_page("FEE STRUCTURE", fee_lines(DEMO), subtitle=DEMO["college"])),
        "income_certificate.pdf": text_pdf("INCOME CERTIFICATE", income_lines(DEMO), subtitle="Office of the Tehsildar, Pune City"),
    }
    produced["clean"] = []
    for name, data in files.items():
        (c / name).write_bytes(data)
        produced["clean"].append(c / name)

    # ---------------- discrepant scenario
    d = out / "discrepant"
    d.mkdir(exist_ok=True)
    bad = dict(DEMO)
    bad_marks = dict(DEMO, name="Arav Sharma", marks=("401", "500", "80.20", "2022"))
    bad_id = dict(DEMO, dob="14/08/2004")
    bad_income = dict(DEMO, income="Rs. 4,80,000")
    files = {
        "pan_card.png": to_png(pan_card(bad_id)),
        "aadhaar.jpg": to_jpg(aadhaar(bad)),
        "marksheet_class12.png": to_png(render_page("STATEMENT OF MARKS", marksheet_lines(bad_marks), subtitle="State Board of Higher Secondary Education", noise=True)),
        "admission_letter.pdf": text_pdf("OFFER OF ADMISSION", admission_lines(bad, status="provisional"), subtitle=DEMO["college"], producer="Adobe Photoshop 25.0"),
        "income_certificate.pdf": text_pdf("INCOME CERTIFICATE", income_lines(bad_income), subtitle="Office of the Tehsildar, Pune City"),
    }
    produced["discrepant"] = []
    for name, data in files.items():
        (d / name).write_bytes(data)
        produced["discrepant"].append(d / name)

    # ---------------- invalid files for ingestion tests
    inv = out / "invalid"
    inv.mkdir(exist_ok=True)
    (inv / "fake.pdf").write_bytes(b"This is not really a PDF file at all")
    (inv / "truncated.png").write_bytes(to_png(pan_card(DEMO))[:4000])
    (inv / "notes.txt").write_bytes(b"plain text")
    (inv / "png_named_as.jpg").write_bytes(to_png(pan_card(DEMO)))
    produced["invalid"] = sorted(inv.iterdir())
    return produced


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "documents"
    result = generate(target)
    for k, v in result.items():
        print(k, [p.name for p in v])
