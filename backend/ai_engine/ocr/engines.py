"""OCR engine adapters.

`TesseractEngine` is the default, fully local engine. `PaddleOCREngine` is an optional adapter
used when OCR_ENGINE=paddle and the `paddleocr` package is installed. Any engine failure raises
`OCRUnavailableError` - the pipeline turns that into a REVIEW outcome, never a PASS.
"""
from __future__ import annotations

import logging
import shutil
from abc import ABC, abstractmethod

import numpy as np

logger = logging.getLogger(__name__)


class OCRUnavailableError(RuntimeError):
    pass


class OCREngine(ABC):
    name: str

    @abstractmethod
    def recognize(self, image: np.ndarray) -> tuple[str, float, int]:
        """Return (text, confidence 0..1, word_count)."""

    def detect_rotation(self, image: np.ndarray) -> int | None:
        """Clockwise turn (0, 90, 180 or 270 degrees) that would make the page upright, or None if unsure."""
        return None


class TesseractEngine(OCREngine):
    name = "tesseract"

    def __init__(self, tesseract_cmd: str | None = None, lang: str = "eng+hin"):
        try:
            import pytesseract
        except ImportError as exc:
            raise OCRUnavailableError("pytesseract is not installed") from exc
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        elif not shutil.which("tesseract"):
            raise OCRUnavailableError("The tesseract binary was not found on PATH. Install tesseract-ocr.")
        self._pt = pytesseract
        self.lang = self._installed(lang)

    def _installed(self, lang: str) -> str:
        """Keep only installed language packs, so a machine without Hindi data still reads English."""
        try:
            available = set(self._pt.get_languages())
        except Exception as exc:
            raise OCRUnavailableError(f"Tesseract could not list its languages: {exc}") from exc
        wanted = [part for part in lang.split("+") if part]
        usable = [part for part in wanted if part in available]
        if not usable:
            raise OCRUnavailableError(f"None of the Tesseract language packs {', '.join(wanted)} is installed.")
        if usable != wanted:
            logger.warning("Tesseract language packs not installed: %s. Documents in those languages will not be read.", ", ".join(sorted(set(wanted) - set(usable))))
        return "+".join(usable)

    def detect_rotation(self, image: np.ndarray) -> int | None:
        try:
            return int(self._pt.image_to_osd(image, output_type=self._pt.Output.DICT)["rotate"])
        except Exception:  # raised when there is too little text to tell, or no osd data
            return None

    def recognize(self, image: np.ndarray) -> tuple[str, float, int]:
        try:
            data = self._pt.image_to_data(image, lang=self.lang, config="--oem 1 --psm 6", output_type=self._pt.Output.DICT)
        except Exception as exc:  # TesseractError, TesseractNotFoundError, ...
            raise OCRUnavailableError(f"Tesseract failed: {exc}") from exc
        lines: dict[tuple, list[str]] = {}
        confs: list[float] = []
        for i, word in enumerate(data["text"]):
            word = (word or "").strip()
            conf = float(data["conf"][i])
            if not word or conf < 0:
                continue
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            lines.setdefault(key, []).append(word)
            confs.append(conf)
        text = "\n".join(" ".join(ws) for _, ws in sorted(lines.items()))
        mean = (sum(confs) / len(confs) / 100.0) if confs else 0.0
        return text, round(mean, 4), len(confs)


class PaddleOCREngine(OCREngine):  # pragma: no cover - optional heavy dependency
    name = "paddle"

    def __init__(self):
        try:
            from paddleocr import PaddleOCR
        except ImportError as exc:
            raise OCRUnavailableError("paddleocr is not installed. pip install paddleocr paddlepaddle to enable it.") from exc
        self._ocr = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)

    def recognize(self, image: np.ndarray) -> tuple[str, float, int]:
        try:
            result = self._ocr.ocr(image, cls=True)
        except Exception as exc:
            raise OCRUnavailableError(f"PaddleOCR failed: {exc}") from exc
        lines, confs = [], []
        for page in result or []:
            for _box, (text, conf) in page or []:
                lines.append(text)
                confs.append(float(conf))
        return "\n".join(lines), round(sum(confs) / len(confs), 4) if confs else 0.0, sum(len(l.split()) for l in lines)


def build_engine(name: str = "tesseract", tesseract_cmd: str | None = None, languages: str = "eng+hin") -> OCREngine:
    if name == "paddle":
        return PaddleOCREngine()
    return TesseractEngine(tesseract_cmd=tesseract_cmd, lang=languages)
