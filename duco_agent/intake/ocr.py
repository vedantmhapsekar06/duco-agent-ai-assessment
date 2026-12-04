"""Offline OCR with layout reconstruction (deskew + row grouping)."""

import math
from statistics import median

import numpy as np
from PIL import Image, ImageOps

from .errors import ExtractionError

STRATEGIES = ("raw", "enhanced")
_engine = None


def _get_engine():
    global _engine
    if _engine is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as exc:  # pragma: no cover - environment problem
            raise ExtractionError("rapidocr-onnxruntime is not installed") from exc
        _engine = RapidOCR()
    return _engine


def _preprocess(image: Image.Image, strategy: str) -> Image.Image:
    image = image.convert("RGB")
    if strategy == "enhanced":
        grey = ImageOps.autocontrast(image.convert("L"), cutoff=1)
        grey = grey.resize((int(grey.width * 1.6), int(grey.height * 1.6)), Image.LANCZOS)
        image = grey.convert("RGB")
    return image


def group_rows(boxes):
    """Turn OCR boxes [(quad, text, score)] into reading-order text rows."""
    if not boxes:
        return []
    angles, heights = [], []
    for quad, _, _ in boxes:
        (x0, y0), (x1, y1) = quad[0], quad[1]
        heights.append(math.dist(quad[0], quad[3]))
        if x1 - x0 > 150:
            angles.append(math.atan2(y1 - y0, x1 - x0))
    angle = median(angles) if angles else 0.0
    cells = []
    for quad, text, _ in boxes:
        cx = sum(p[0] for p in quad) / 4
        cy = sum(p[1] for p in quad) / 4
        rx = cx * math.cos(angle) + cy * math.sin(angle)
        ry = -cx * math.sin(angle) + cy * math.cos(angle)
        cells.append((ry, rx, text))
    cells.sort()
    tolerance = median(heights) * 0.6
    rows, current = [], [cells[0]]
    for cell in cells[1:]:
        if cell[0] - current[-1][0] <= tolerance:
            current.append(cell)
        else:
            rows.append(current)
            current = [cell]
    rows.append(current)
    return ["  |  ".join(c[2] for c in sorted(row, key=lambda c: c[1])) for row in rows]


def read_image(path, strategy: str = "raw"):
    """Return (rows, mean_confidence) for an image using the given strategy."""
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown OCR strategy {strategy!r}")
    try:
        with Image.open(path) as source:
            image = _preprocess(source, strategy)
    except OSError as exc:
        raise ExtractionError(f"cannot open image {path}: {exc}") from exc
    result, _ = _get_engine()(np.asarray(image)[:, :, ::-1].copy())
    if not result:
        raise ExtractionError(f"OCR found no text in {path}")
    boxes = [(quad, text, float(score)) for quad, text, score in result]
    confidence = sum(b[2] for b in boxes) / len(boxes)
    return group_rows(boxes), round(confidence, 3)
