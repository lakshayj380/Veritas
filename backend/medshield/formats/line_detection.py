"""Bounded visual line proposals for image OCR; not a handwriting classifier."""
from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

MAX_SIDE = 1600
MAX_PROPOSALS = 32
MAX_PIECES = 512


def visual_text_lines(image: Image.Image) -> list[tuple[int, int, int, int]]:
    """Return original-pixel boxes with text-like connected-component evidence.

    These are proposals only, not a guarantee that all text has been found.
    """
    if image.width < 32 or image.height < 32:
        return []
    scale = min(1.0, MAX_SIDE / max(image.width, image.height))
    width, height = max(32, round(image.width * scale)), max(32, round(image.height * scale))
    gray = np.asarray(image.convert("L").resize((width, height), Image.Resampling.BILINEAR))
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    mask = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 51, 18)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    valid = np.zeros(len(stats), dtype=np.uint8)
    for index, (_, _, cw, ch, area) in enumerate(stats[1:], 1):
        if 4 <= ch <= min(80, height * .16) and 2 <= cw <= width * .12 and 6 <= area <= width * height * .015:
            valid[index] = 255
    mask = valid[labels]
    join_width = max(5, min(25, round(width * .02)))
    joined = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (join_width, 3)))
    _, _, parts, _ = cv2.connectedComponentsWithStats(joined)
    pieces = sorted([(int(x), int(y), int(x + cw), int(y + ch)) for x, y, cw, ch, area in parts[1:]
                     if cw >= max(25, width * .045) and 8 <= ch <= min(90, height * .16) and area >= 60],
                    key=lambda box: (box[1], box[0]))[:MAX_PIECES]
    groups: list[list[int]] = []
    for x0, y0, x1, y1 in pieces:
        for group in groups:
            gx0, gy0, gx1, gy1 = group
            overlap = max(0, min(y1, gy1) - max(y0, gy0))
            gap = max(0, max(x0, gx0) - min(x1, gx1))
            if overlap >= .3 * min(y1 - y0, gy1 - gy0) and gap <= width * .16 and max(y1, gy1) - min(y0, gy0) <= height * .2:
                group[:] = [min(x0, gx0), min(y0, gy0), max(x1, gx1), max(y1, gy1)]
                break
        else:
            groups.append([x0, y0, x1, y1])
    result = []
    for x0, y0, x1, y1 in sorted(groups, key=lambda box: (box[1], box[0]))[:MAX_PROPOSALS]:
        result.append((max(0, int(x0 / scale)), max(0, int(y0 / scale)),
                       min(image.width, int(np.ceil(x1 / scale))), min(image.height, int(np.ceil(y1 / scale)))))
    return result
