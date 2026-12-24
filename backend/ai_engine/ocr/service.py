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
MAX_PAGE_PIXELS = 25_000_000  # an A3 page at 300 dpi is 17 million


# A page read at least this well is the right way up, so the other directions are not tried.
UPRIGHT_MIN_CONFIDENCE = 0.75
UPRIGHT_MIN_WORDS = 8


def _ocr_image(engine: OCREngine, img: np.ndarray, page_no: int) -> PageText:
    def read(turn: int) -> tuple[str, float, int]:
        return engine.recognize(preprocess(np.rot90(img, -turn // 90).copy() if turn else img)[0])

    def clear(r: tuple[str, float, int]) -> bool:
        return r[1] >= UPRIGHT_MIN_CONFIDENCE and r[2] >= UPRIGHT_MIN_WORDS

    results = {0: read(0)}
    if not clear(results[0]):
        # Photos often arrive sideways or upside down. Try the likely direction first, then the rest.
        guess = engine.detect_rotation(preprocess(img)[0])
        for turn in sorted((90, 180, 270), key=lambda t: t != guess):
            results[turn] = read(turn)
            if clear(results[turn]):
                break
    text, conf, words = max(results.values(), key=lambda r: r[1] * min(r[2], 30))
    return PageText(page=page_no, text=text, confidence=conf, method=engine.name, word_count=words)


def run_ocr(data: bytes, mime_type: str, *, engine: OCREngine | None = None, engine_name: str = "tesseract", dpi: int = 200, tesseract_cmd: str | None = None, languages: str = "eng+hin") -> OCRResult:
    pages: list[PageText] = []
    _engine = engine

    def get_engine() -> OCREngine:
        nonlocal _engine
        if _engine is None:
            _engine = build_engine(engine_name, tesseract_cmd, languages)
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
                # A page can claim to be metres wide; render it smaller instead of running out of memory
                pixels = page.rect.width * page.rect.height * (dpi / 72) ** 2
                pix = page.get_pixmap(dpi=max(1, int(dpi * min(1.0, (MAX_PAGE_PIXELS / pixels) ** 0.5))))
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
