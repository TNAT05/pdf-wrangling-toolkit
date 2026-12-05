"""Image preprocessing for OCR (OpenCV + NumPy)."""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image


def pil_to_bgr(img: Image.Image) -> np.ndarray:
    """Convert a PIL image to an OpenCV BGR array."""
    return cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)


def bgr_to_pil(arr: np.ndarray) -> Image.Image:
    """Convert an OpenCV array (gray or BGR) back to PIL."""
    if arr.ndim == 2:
        return Image.fromarray(arr)
    return Image.fromarray(cv2.cvtColor(arr, cv2.COLOR_BGR2RGB))


def to_gray(arr: np.ndarray) -> np.ndarray:
    return arr if arr.ndim == 2 else cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY)


def estimate_skew_angle(gray: np.ndarray) -> float:
    """Estimate page skew in degrees (positive = text rotated counter-clockwise).

    Uses the minimum-area rectangle around dark pixels; reliable for text pages
    with small skew (|angle| < ~45 deg). Returns 0.0 when there is too little ink.
    """
    _, bw = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    pts = cv2.findNonZero(bw)
    if pts is None or len(pts) < 50:
        return 0.0
    angle = cv2.minAreaRect(pts)[-1]
    # normalise to (-45, 45]
    angle = angle % 90
    if angle > 45:
        angle -= 90
    return float(angle)


def deskew(arr: np.ndarray, max_angle: float = 15.0) -> np.ndarray:
    """Rotate the image to straighten text. Skews beyond ``max_angle`` are ignored
    (they are more likely a layout artefact than a tilted scan)."""
    gray = to_gray(arr)
    angle = estimate_skew_angle(gray)
    if abs(angle) < 0.2 or abs(angle) > max_angle:
        return arr
    h, w = arr.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    border = 255 if arr.ndim == 2 else (255, 255, 255)
    return cv2.warpAffine(arr, m, (w, h), flags=cv2.INTER_CUBIC,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=border)


def binarize(gray: np.ndarray, method: str = "otsu") -> np.ndarray:
    """Black-and-white image. ``otsu`` for even lighting, ``adaptive`` for shadows."""
    if method == "otsu":
        return cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
    if method == "adaptive":
        return cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                     cv2.THRESH_BINARY, 31, 15)
    raise ValueError("method must be 'otsu' or 'adaptive'")


def preprocess_for_ocr(img: Image.Image, denoise: bool = True, straighten: bool = True,
                       threshold: str | None = "otsu", min_height: int = 1500) -> Image.Image:
    """Standard pipeline: upscale small images, grayscale, denoise, deskew, binarize.

    Set ``threshold=None`` to keep grayscale (sometimes better for clean scans).
    """
    arr = pil_to_bgr(img)
    h = arr.shape[0]
    if h < min_height:
        f = min_height / h
        arr = cv2.resize(arr, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)
    gray = to_gray(arr)
    if denoise:
        gray = cv2.fastNlMeansDenoising(gray, None, h=15)
    if straighten:
        gray = deskew(gray)
    if threshold:
        gray = binarize(gray, threshold)
    return bgr_to_pil(gray)
