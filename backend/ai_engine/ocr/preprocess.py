"""OpenCV image preprocessing to improve OCR accuracy on scans and phone photos."""
from __future__ import annotations

import cv2
import numpy as np


def to_gray(img: np.ndarray) -> np.ndarray:
    if img.ndim == 3:
        return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return img


def upscale_if_small(gray: np.ndarray, min_width: int = 1400) -> np.ndarray:
    h, w = gray.shape[:2]
    if w < min_width:
        scale = min_width / w
        gray = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)
    return gray


def flatten_light(gray: np.ndarray) -> np.ndarray:
    """Divide out shadows and uneven light, so that the page is white wherever the text is dark."""
    h, w = gray.shape[:2]
    small = cv2.resize(gray, (max(w // 4, 1), max(h // 4, 1)), interpolation=cv2.INTER_AREA)
    # Dilation removes the (dark, thin) text; the median keeps the edge of a hard shadow in place.
    paper = cv2.medianBlur(cv2.dilate(small, np.ones((9, 9), np.uint8)), 21)
    return cv2.divide(gray, cv2.resize(paper, (w, h), interpolation=cv2.INTER_LINEAR), scale=255)


def page_corners(flat: np.ndarray) -> np.ndarray | None:
    """Corners (top-left, top-right, bottom-right, bottom-left) of the largest four-sided outline: the edge of
    the sheet or card, or a frame printed on it. None when there is no convincing one."""
    h, w = flat.shape[:2]
    scale = min(1.0, 1000 / max(h, w))
    small = cv2.resize(flat, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    lines = cv2.dilate(cv2.inRange(small, 0, 200), np.ones((3, 3), np.uint8))
    best, best_area = None, 0.15 * small.size
    for contour in cv2.findContours(lines, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]:
        area = cv2.contourArea(contour)
        if area <= best_area:
            continue
        quad = cv2.approxPolyDP(contour, 0.02 * cv2.arcLength(contour, True), True)
        if len(quad) == 4 and cv2.isContourConvex(quad):
            best, best_area = quad.reshape(4, 2).astype(np.float32) / scale, area
    if best is None:
        return None
    total, diff = best.sum(axis=1), best[:, 0] - best[:, 1]
    corners = np.array([best[total.argmin()], best[diff.argmax()], best[total.argmax()], best[diff.argmin()]], np.float32)
    return corners if len(np.unique(corners, axis=0)) == 4 else None


def straighten_perspective(flat: np.ndarray, min_slope: float = 1.0, max_slope: float = 20.0) -> tuple[np.ndarray, bool]:
    """Undo the camera angle, which leaves text lines sloping differently across the page.

    The whole image is transformed, never cropped, so text outside a printed frame is kept.
    """
    corners = page_corners(flat)
    if corners is None:
        return flat, False
    tl, tr, br, bl = corners
    slopes = [abs(np.degrees(np.arctan2(b[1] - a[1], b[0] - a[0]))) for a, b in ((tl, tr), (bl, br))]
    slopes += [abs(np.degrees(np.arctan2(b[0] - a[0], b[1] - a[1]))) for a, b in ((tl, bl), (tr, br))]
    if max(slopes) < min_slope or max(slopes) > max_slope:
        return flat, False
    x0, x1 = (tl[0] + bl[0]) / 2, (tr[0] + br[0]) / 2
    y0, y1 = (tl[1] + tr[1]) / 2, (bl[1] + br[1]) / 2
    m = cv2.getPerspectiveTransform(corners, np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], np.float32))
    h, w = flat.shape[:2]
    return cv2.warpPerspective(flat, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=255), True


def estimate_skew(gray: np.ndarray, max_angle: float = 10.0) -> float:
    """Angle in degrees that makes the text lines horizontal.

    Tries small rotations and keeps the one where rows of pixels are most clearly either text or gap.
    Unlike a bounding box around the dark pixels, this is not misled by the table behind a photographed page.
    """
    scale = 800 / max(gray.shape[:2])
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else gray
    ink = cv2.adaptiveThreshold(small, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 15, 12)
    if cv2.countNonZero(ink) < 200:
        return 0.0
    h, w = ink.shape[:2]

    def sharpness(angle: float) -> float:
        m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
        rows = cv2.reduce(cv2.warpAffine(ink, m, (w, h), flags=cv2.INTER_NEAREST), 1, cv2.REDUCE_SUM, dtype=cv2.CV_32F)
        return float(np.square(np.diff(rows[:, 0])).sum())

    best = max(np.arange(-max_angle, max_angle + 0.5, 1.0), key=sharpness)
    best = max(np.arange(best - 0.8, best + 0.9, 0.2), key=sharpness)
    return float(best) if sharpness(best) > 1.1 * sharpness(0.0) else 0.0


def deskew(gray: np.ndarray) -> tuple[np.ndarray, float]:
    angle = estimate_skew(gray)
    if abs(angle) < 0.3:
        return gray, 0.0
    h, w = gray.shape[:2]
    m = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
    rotated = cv2.warpAffine(gray, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return rotated, angle


def blur_score(gray: np.ndarray) -> float:
    """Variance of the Laplacian; low values indicate a blurry image."""
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def preprocess(img: np.ndarray) -> tuple[np.ndarray, dict]:
    gray = to_gray(img)
    gray = upscale_if_small(gray)
    sharpness = blur_score(gray)
    gray = flatten_light(gray)
    gray, straightened = straighten_perspective(gray)
    gray, angle = deskew(gray)
    return gray, {"perspective_corrected": straightened, "deskew_angle": round(angle, 2), "sharpness": round(sharpness, 1), "width": int(gray.shape[1]), "height": int(gray.shape[0])}


def decode_image(data: bytes) -> np.ndarray:
    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Image could not be decoded")
    return img
