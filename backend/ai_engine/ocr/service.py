"""Stage 3a - OCR. Produces per-page text with confidence and the method used.

Digital PDFs with a real text layer are read directly (exact text). Scanned PDFs and images are
rasterised, preprocessed with OpenCV and passed to the OCR engine.
"""
from __future__ import annotations

import numpy as np

from ai_engine.ocr.engines import OCREngine, OCRUnavailableError, build_engine
from ai_engine.ocr.preprocess import decode_image, preprocess
from ai_engine.types import OCRResult, PageText

TEXT_LAYER_MIN_CHARS = 40


def _ocr_image(engine: OCREngine, img: np.ndarray, page_no: int) -> PageText:
    processed, _info = preprocess(img)
    text, conf, words = engine.recognize(processed)
    if words < 5:
        # Binarisation occasionally hurts clean renders; retry on the plain grayscale image.
        import cv2

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
        t2, c2, w2 = engine.recognize(gray)
        if w2 > words:
            text, conf, words = t2, c2, w2
    return PageText(page=page_no, text=text, confidence=conf, method=engine.name, word_count=words)


def run_ocr(data: bytes, mime_type: str, *, engine: OCREngine | None = None, engine_name: str = "tesseract", dpi: int = 200, tesseract_cmd: str | None = None) -> OCRResult:
    pages: list[PageText] = []
    _engine = engine

    def get_engine() -> OCREngine:
        nonlocal _engine
        if _engine is None:
            _engine = build_engine(engine_name, tesseract_cmd)
        return _engine

    if mime_type == "application/pdf":
        import pymupdf as fitz

        doc = fitz.open(stream=data, filetype="pdf")
        try:
            for i, page in enumerate(doc, start=1):
                layer = page.get_text("text").strip()
                if len(layer) >= TEXT_LAYER_MIN_CHARS:
                    pages.append(PageText(page=i, text=layer, confidence=0.99, method="pdf_text_layer", word_count=len(layer.split())))
                    continue
                pix = page.get_pixmap(dpi=dpi)
                img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
                if pix.n == 4:
                    img = img[:, :, :3]
                img = img[:, :, ::-1].copy()  # RGB -> BGR for OpenCV
                pages.append(_ocr_image(get_engine(), img, i))
        finally:
            doc.close()
        methods = {p.method for p in pages}
        engine_used = "pdf_text_layer" if methods == {"pdf_text_layer"} else get_engine().name if _engine else "pdf_text_layer"
        return OCRResult(engine=engine_used, pages=pages)

    if mime_type in ("image/jpeg", "image/png"):
        img = decode_image(data)
        eng = get_engine()
        pages.append(_ocr_image(eng, img, 1))
        return OCRResult(engine=eng.name, pages=pages)

    raise OCRUnavailableError(f"Unsupported type for OCR: {mime_type}")
