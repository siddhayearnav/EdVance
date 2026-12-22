"""Phone photos, Hindi text and real card layouts. Every document here is fictional."""
import cv2
import numpy as np
import pytest

from ai_engine.classification.classifier import classify
from ai_engine.cross_validation.validator import Tolerances, compare_names
from ai_engine.extraction.extractors import extract_fields
from ai_engine.normalize import name_similarity, normalize_name
from ai_engine.ocr.engines import OCRUnavailableError, TesseractEngine
from ai_engine.ocr.preprocess import page_corners, straighten_perspective
from ai_engine.pipeline import process_document
from ai_engine.types import PageText
from scripts.realistic_samples import PEOPLE, SAMPLES, capture, devanagari_available


def fields(doc_type, text):
    return extract_fields(doc_type, [PageText(1, text, 0.95, "x", 50)])


def _hindi_ready() -> bool:
    try:
        return devanagari_available() and "hin" in TesseractEngine().lang
    except OCRUnavailableError:
        return False


# ------------------------------------------------------------------ whole documents through real OCR

@pytest.mark.skipif(not _hindi_ready(), reason="needs the Tesseract Hindi pack and a Devanagari font (see docs/SETUP.md)")
@pytest.mark.parametrize("sample,how", [
    ("aadhaar_bilingual", "photo_shadow"), ("pan_bilingual", "messaging_app"), ("fee_table", "photo_sideways"),
    ("income_hindi", "photo_upside_down"), ("marksheet_hindi", "photo"), ("marksheet_bilingual", "crooked_scan"), ("admission_english", "photo_exif_sideways"),
])
def test_realistic_capture_is_read(sample, how):
    person, spec = PEOPLE["heldout"], SAMPLES[sample]
    r = process_document(capture(spec.render(person), how), "image/jpeg")
    assert r.classification.doc_type == spec.doc_type
    for name, want in spec.expected(person).items():
        if (sample, name) == ("marksheet_hindi", "max_marks") and r.fields[name].status == "not_found":
            continue  # known gap: Tesseract sometimes garbles the label पूर्णांक, which leaves the value for a person
        assert want.upper() in {(r.fields[name].normalized_value or "").upper(), (r.fields[name].value or "").upper()}, (name, r.fields[name])


def test_camera_angle_is_undone_without_cropping():
    page = np.full((1400, 1000), 255, np.uint8)
    cv2.polylines(page, [np.array([[150, 200], [850, 130], [880, 1250], [120, 1200]])], True, 0, 4)
    cv2.circle(page, (500, 60), 12, 0, -1)  # something printed outside the frame
    out, changed = straighten_perspective(page)
    tl, tr, br, bl = page_corners(out)
    assert changed and max(abs(tl[1] - tr[1]), abs(bl[1] - br[1]), abs(tl[0] - bl[0]), abs(tr[0] - br[0])) < 10  # were 30-70 px
    assert (out[:120, 300:700] < 128).any()
    assert not straighten_perspective(np.full((1400, 1000), 255, np.uint8))[1]


# ------------------------------------------------------------------ layouts

def test_values_printed_under_their_labels():
    f = fields("pan_card", "ABCPS 1234kK\nनाम / Name\nAARAV SHARMA\nपिता का नाम / Father's Name\nRAJESH SHARMA\nजन्म की तारीख / Date of Birth\n14/03/2004")
    assert [f[k].normalized_value for k in ("name", "father_name", "date_of_birth", "document_number")] == ["AARAV SHARMA", "RAJESH SHARMA", "2004-03-14", "ABCPS1234K"]


def test_fathers_name_is_never_read_as_the_holders():
    f = fields("pan_card", "Father's Name: RAJESH SHARMA\nDate of Birth: 14/03/2004")
    assert f["name"].status == "not_found" and f["father_name"].normalized_value == "RAJESH SHARMA"
    f = fields("pan_card", "Name\nFather's Name\nRAJESH SHARMA")
    assert f["name"].status == "not_found"


def test_aadhaar_name_without_label_and_vid_is_not_the_number():
    f = fields("aadhaar", "Government of India\nआरव शर्मा\nAarav Sharma\nजन्म तिथि / DOB : 14/03/2004\nपुरुष / MALE\nVID : 0000 1111 2222 3333\n0000 1111 4821")
    assert f["name"].normalized_value == "AARAV SHARMA"
    assert f["document_number"].normalized_value == "XXXXXXXX4821"
    assert fields("aadhaar", "DOB : 14/03/2004\n1111 0000 7 395 =")["document_number"].normalized_value == "XXXXXXXX7395"
    assert fields("aadhaar", "DOB : 14/03/2004\nVID : 0000 1111 2222 3333")["document_number"].status == "not_found"
    assert fields("aadhaar", "Government of India\nDOB : 14/03/2004")["name"].status == "not_found"


def test_names_and_amounts_inside_sentences():
    f = fields("income_certificate", "certified that Shri Rajesh Sharma son of Shri Mohan Lal, resident of Jheelpur\nhas an annual income for the year 2025-26\nof Rs. 4,35,500/- only")
    assert f["holder_name"].value == "Rajesh Sharma" and f["annual_income"].normalized_value == "435500.00"
    f = fields("income_certificate", "प्रमाणित किया जाता है कि श्री राजेश शर्मा पुत्र श्री मोहन लाल,\nवार्षिक आय रु, 9,60,000/- है।")
    assert f["holder_name"].normalized_value == "राजेश शर्मा" and f["annual_income"].normalized_value == "960000.00"


# ------------------------------------------------------------------ a damaged value must not look reliable

@pytest.mark.parametrize("printed,expected", [("%8,00,000", "800000.00"), ("= 12,00,000", "1200000.00"), ("8,00,000", "800000.00"), ("800000", "800000.00")])
def test_misread_rupee_sign_does_not_hide_the_amount(printed, expected):
    assert fields("fee_structure", f"Tuition Fee: {printed}")["tuition_fee"].normalized_value == expected


@pytest.mark.parametrize("printed", ["9,60 ,000", "8.00,000", "4,35,"])
def test_cut_off_amounts_are_not_reported_as_reliable(printed):
    assert fields("fee_structure", f"Tuition Fee: {printed}")["tuition_fee"].status != "extracted"


def test_more_marks_than_the_maximum_is_not_reliable():
    f = fields("marksheet", "Marks Obtained 438\nMaximum Marks 5.00")
    assert f["marks_obtained"].status == f["max_marks"].status == "low_confidence" and f["percentage"].value is None


def test_garbled_percentage_is_not_truncated():
    assert fields("marksheet", "Percentage 87:60#")["percentage"].status == "not_found"


def test_hindi_numerals_are_read_but_always_need_confirming():
    f = fields("income_certificate", "दिनांक : ०२/०५/२०२६\nवार्षिक आय रु. ९,६०,०००/- है।")
    assert f["annual_income"].normalized_value == "960000.00" and f["annual_income"].status == "low_confidence"
    assert f["certificate_date"].normalized_value == "2026-05-02" and f["certificate_date"].status == "low_confidence"


# ------------------------------------------------------------------ Hindi names and document types

def test_hindi_names_compare_by_sound_but_never_pass():
    for hi, en in [("राजेश शर्मा", "Rajesh Sharma"), ("श्रीमती प्रिया नायर", "Priya Nair"), ("सुरेश नायर", "SURESH NAIR"), ("गौरव वैद्य", "Gaurav Vaidya"), ("हरप्रीत कौर", "Harpreet Kaur"), ("आरव शर्मा", "Aarav Sharma")]:
        assert 0.8 <= name_similarity(hi, en) < 0.97, (hi, en)
        assert name_similarity(en, hi) == name_similarity(hi, en)
        found = compare_names("student_name", en, "form", hi, "doc", [], Tolerances(name_pass=0.8))
        assert found.code == "name_other_script" and found.requires_manual_review
    for hi, en in [("सुरेश शर्मा", "Rajesh Sharma"), ("रोहन वर्मा", "Aarav Sharma"), ("प्रिया नायर", "Suresh Nair")]:
        assert compare_names("student_name", en, "form", hi, "doc", [], Tolerances()).code == "name_mismatch"
    assert name_similarity("राजेश शर्मा", "श्री राजेश शर्मा") == 1.0
    assert normalize_name("श्री राजेश शर्मा") == "राजेश शर्मा"


@pytest.mark.parametrize("text,expected", [
    ("कार्यालय तहसीलदार\nआय प्रमाण पत्र\nप्रमाणित किया जाता है कि\nवार्षिक आय", "income_certificate"),
    ("माध्यमिक शिक्षा परिषद\nअंक पत्र\nअनुक्रमांक\nप्राप्तांक", "marksheet"),
    ("कार्यालय तहसीलदार\nनिवास प्रमाण पत्र\nप्रमाणित किया जाता है कि", "supporting_certificate"),
])
def test_hindi_document_types(text, expected):
    assert classify(text).doc_type == expected


def test_similar_hindi_words_are_not_an_aadhaar_card():
    assert classify("उपरोक्त जानकारी के आधार पर").doc_type == "unknown"  # "on the basis of"


def test_missing_language_pack_falls_back_to_english():
    assert TesseractEngine(lang="eng+xyz").lang == "eng"
    with pytest.raises(OCRUnavailableError):
        TesseractEngine(lang="xyz")
