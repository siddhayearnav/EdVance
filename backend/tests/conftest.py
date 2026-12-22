"""Test configuration. Uses a separate PostgreSQL database (TEST_DATABASE_URL) and runs the QC
pipeline inline (no Celery broker needed) with real Tesseract OCR."""
import os
import shutil
import tempfile
from pathlib import Path

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://edvance:edvance@localhost:5432/edvance_test")
os.environ["SECRET_KEY"] = "test-secret-key-that-is-long-enough-for-hs256-signing"
os.environ["QC_EXECUTION_MODE"] = "inline"
os.environ["ENVIRONMENT"] = "test"
# Never send real email from tests, whatever the developer's .env says; tests deliver the outbox themselves
os.environ["EMAIL_BACKEND"] = "console"
os.environ["EMAIL_POLL_SECONDS"] = "0"
os.environ["APP_BASE_URL"] = "http://localhost:3000"
_storage = tempfile.mkdtemp(prefix="edvance-test-storage-")
os.environ["STORAGE_LOCAL_ROOT"] = _storage

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed  # noqa: E402

BACKEND = Path(__file__).resolve().parent.parent
FIXTURES = BACKEND / "tests" / "fixtures" / "documents"
STAFF_PASSWORD = "Staff-pass-123"


@pytest.fixture(scope="session", autouse=True)
def _schema():
    if not (FIXTURES / "clean" / "pan_card.png").exists():
        import subprocess, sys

        subprocess.run([sys.executable, str(BACKEND / "scripts" / "generate_sample_documents.py"), str(FIXTURES)], check=True)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    command.upgrade(cfg, "head")  # exercise the real migrations
    yield
    shutil.rmtree(_storage, ignore_errors=True)


@pytest.fixture(autouse=True)
def _clean_db(monkeypatch):
    tables = ", ".join(f'"{t.name}"' for t in reversed(Base.metadata.sorted_tables))
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    monkeypatch.setenv("SEED_ADMIN_PASSWORD", STAFF_PASSWORD)
    monkeypatch.setenv("SEED_MANAGER_PASSWORD", STAFF_PASSWORD)
    with SessionLocal() as db:
        seed(db)
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def login(client: TestClient, email: str, password: str = STAFF_PASSWORD) -> TestClient:
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return client


def new_client() -> TestClient:
    return TestClient(app)


def register_student(client: TestClient, email="student@example.com", name="Aarav Sharma", password="Student123") -> dict:
    r = client.post("/api/auth/register", json={"email": email, "password": password, "full_name": name, "phone": "+91 98765 43210"})
    assert r.status_code == 201, r.text
    return r.json()


DEMO_FORM = {
    "personal": {
        "applicant_name": "Aarav Sharma", "applicant_dob": "2004-03-14", "applicant_gender": "male", "applicant_phone": "+91 98765 43210",
        "applicant_address": "12 Lakeview Road", "applicant_city": "Pune", "applicant_state": "Maharashtra", "applicant_postal_code": "411001",
        "applicant_pan": "ABCPS1234K", "applicant_aadhaar_last4": "4821",
    },
    "course": {
        "institution_name": "Northfield Institute of Technology", "university_name": "State Technical University",
        "course_name": "B.Tech Computer Science and Engineering", "course_level": "undergraduate", "course_duration_months": 48,
        "course_start_date": "2026-08-01", "study_country": "India", "admission_status": "confirmed",
    },
    "loan": {"requested_amount": 1000000, "tenure_months": 120},
    "financial": {
        "tuition_fee": 800000, "living_expenses": 320000, "other_expenses": 80000, "own_contribution": 200000, "scholarship_amount": 0,
        "family_annual_income": 960000, "existing_monthly_emi": 0, "collateral_offered": True, "collateral_type": "residential property",
        "collateral_value": 2500000, "credit_check_consent": False,
    },
    "academic_records": [
        {"level": "higher_secondary", "examination": "Higher Secondary (Class XII)", "institution": "Green Valley Senior Secondary School",
         "board_or_university": "State Board of Higher Secondary Education", "marks_obtained": 438, "max_marks": 500, "passing_year": 2022},
    ],
    "co_applicants": [
        {"full_name": "Rajesh Sharma", "relationship_to_student": "father", "occupation_type": "self_employed", "employer_name": "Sharma Traders",
         "annual_income": 960000, "existing_monthly_emi": 0, "phone": "+91 91234 56789"},
    ],
}

CLEAN_DOCS = [
    ("pan_card.png", "pan_card"), ("aadhaar.jpg", "aadhaar"), ("marksheet_class12.png", "marksheet"),
    ("admission_letter.pdf", "admission_letter"), ("fee_structure.pdf", "fee_structure"), ("income_certificate.pdf", "income_certificate"),
]


def create_application(client: TestClient, form: dict | None = None) -> dict:
    products = client.get("/api/catalog/loan-products").json()
    dom = next(p for p in products if p["code"] == "EDU-DOM")
    r = client.post("/api/applications", json={"loan_product_id": dom["id"]})
    assert r.status_code == 201, r.text
    app_id = r.json()["id"]
    r = client.patch(f"/api/applications/{app_id}", json=form or DEMO_FORM)
    assert r.status_code == 200, r.text
    return r.json()


def upload(client: TestClient, app_id: str, scenario: str, filename: str, declared: str, belongs_to: str = "student"):
    path = FIXTURES / scenario / filename
    mime = {"png": "image/png", "jpg": "image/jpeg", "pdf": "application/pdf"}[filename.rsplit(".", 1)[1]]
    with open(path, "rb") as f:
        return client.post(f"/api/applications/{app_id}/documents", files={"file": (filename, f, mime)},
                           data={"declared_type": declared, "belongs_to": "co_applicant" if declared == "income_certificate" else belongs_to})
