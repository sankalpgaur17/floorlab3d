"""Dimension lines on a PDF and the numbers written on them."""
import math
import re
import shlex
from shapely import STRtree
from shapely.geometry import LineString, Point
from .lengths import parse_length
from .model import Dimension, Drawing

__all__ = ["parse_length", "detect_unit", "dimension_spans", "find_dimensions"]

MAX_TICK = 20.0      # points on paper

def detect_unit(texts) -> str:
    numbers = [t.strip() for t in texts if re.search(r"\d", t)]
    if any(re.search(r"\d\s*['′\"″]", t) for t in numbers):
        return "ft"
    if numbers and all(re.fullmatch(r"\d+[.,]\d{1,2}", t) for t in numbers):
        return "m"
    return "mm"

def _along(a, b, p):
    """(distance along a->b, signed distance off it)"""
    length = math.dist(a, b)
    u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
    v = (p[0] - a[0], p[1] - a[1])
    return v[0] * u[0] + v[1] * u[1], u[0] * v[1] - u[1] * v[0]

def dimension_spans(drawing: Drawing) -> list[tuple]:
    """(a, b) between neighbouring ticks or arrow heads on a line."""
    short, long = [], []
    for s in drawing.segments:
        (short if math.dist(s.a, s.b) <= MAX_TICK else long).append(s)
    centres = [((s.a[0] + s.b[0]) / 2, (s.a[1] + s.b[1]) / 2, s) for s in short]
    spans = []
    tree = STRtree([Point(x, y) for x, y, _ in centres]) if centres else None
    marks_tree = STRtree([Point(p) for p in drawing.marks]) if drawing.marks else None
    for line in long:
        length = math.dist(line.a, line.b)
        angle = math.atan2(line.b[1] - line.a[1], line.b[0] - line.a[0])
        shape = LineString([line.a, line.b])
        marks = []
        near = tree.query(shape, predicate="dwithin", distance=0.6) if tree else []
        for x, y, tick in (centres[i] for i in near):
            turn = math.atan2(tick.b[1] - tick.a[1], tick.b[0] - tick.a[0]) - angle
            if abs(math.sin(turn)) < 0.3:
                continue
            t, off = _along(line.a, line.b, (x, y))
            if abs(off) <= 0.6 and -0.6 <= t <= length + 0.6:
                marks.append(t)
        for p in (drawing.marks[i] for i in (marks_tree.query(shape, predicate="dwithin", distance=0.6) if marks_tree else [])):
            t, off = _along(line.a, line.b, p)
            if abs(off) <= 0.6 and (abs(t) <= 0.6 or abs(t - length) <= 0.6):
                marks.append(t)
        cleaned = []
        for t in sorted(marks):
            if not cleaned or t - cleaned[-1] > 2:
                cleaned.append(t)
        u = ((line.b[0] - line.a[0]) / length, (line.b[1] - line.a[1]) / length)
        at = lambda t: (line.a[0] + u[0] * t, line.a[1] + u[1] * t)
        spans += [(at(t0), at(t1)) for t0, t1 in zip(cleaned, cleaned[1:])]
    return spans

def _match(label, spans):
    """The dimension span this label is written on."""
    rad = math.radians(label.angle)
    best = None
    for i, (a, b) in enumerate(spans):
        if abs(math.sin(math.atan2(b[1] - a[1], b[0] - a[0]) - rad)) > 0.1:
            continue
        t, off = _along(a, b, label.pos)
        length = math.dist(a, b)
        if abs(off) <= 2 * label.size and 0.2 * length <= t <= 0.8 * length:
            if best is None or abs(off) < best[0]:
                best = (abs(off), i)
    return None if best is None else best[1]

def find_dimensions(drawing: Drawing, unit: str | None = None) -> list[Dimension]:
    spans = dimension_spans(drawing)
    found = []
    for label in drawing.labels:
        if not re.search(r"\d", label.text):
            continue
        i = _match(label, spans)
        if i is not None:
            found.append((label, spans[i]))
    unit = unit or detect_unit([l.text for l, _ in found])
    return [Dimension(f"d{n}", parse_length(l.text, unit), l.text, a, b, l.pos, "pdf-text")
            for n, (l, (a, b)) in enumerate(found)]

DPI = 300
OCR_CONFIG = "--psm 7 -c " + shlex.quote("tessedit_char_whitelist=0123456789.'\"-")

def ocr_missing(pdf_path, page: int, drawing: Drawing, dims: list[Dimension], unit: str) -> list[Dimension]:
    """Read numbers drawn as shapes above dimension lines that have no text."""
    have = {(d.p1, d.p2) for d in dims}
    spans = [s for s in dimension_spans(drawing) if s not in have]
    if not spans:
        return []
    import pypdfium2 as pdfium
    import pytesseract
    pdf = pdfium.PdfDocument(pdf_path)
    try:
        image = pdf[page].render(scale=DPI / 72, grayscale=True).to_pil()
    finally:
        pdf.close()
    k = DPI / 72
    found = []
    for a, b in spans:
        length = math.dist(a, b)
        if length < 15:
            continue
        u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
        if u[0] < -0.01 or (abs(u[0]) <= 0.01 and u[1] < 0):     # read left to right, or upwards
            u = (-u[0], -u[1])
        up = (-u[1], u[0])
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        half = min(length * 0.4, 45)
        # the box just above the line, mapped so that it comes out upright
        def pixel(along, above):
            x = mid[0] + u[0] * along + up[0] * above
            y = mid[1] + u[1] * along + up[1] * above
            return (x * k, image.height - y * k)
        quad = [pixel(-half, 16), pixel(-half, 1), pixel(half, 1), pixel(half, 16)]
        size = (round(2 * half * k), round(15 * k))
        crop = image.transform(size, 3, [c for p in quad for c in p], resample=2, fillcolor=255)  # 3 = QUAD
        if crop.getextrema()[0] > 128:
            continue                                            # nothing written there
        padded = crop.crop((-20, -20, size[0] + 20, size[1] + 20)).point(lambda v: 255 if v > 160 else 0)
        padded.paste(255, (0, 0, padded.width, 20))
        padded.paste(255, (0, padded.height - 20, padded.width, padded.height))
        padded.paste(255, (0, 0, 20, padded.height))
        padded.paste(255, (padded.width - 20, 0, padded.width, padded.height))
        text = pytesseract.image_to_string(padded, config=OCR_CONFIG).strip().strip(".-")
        if re.search(r"\d", text):
            position = (mid[0] + up[0] * 7, mid[1] + up[1] * 7)
            found.append(Dimension(f"o{len(found)}", parse_length(text, unit), text, a, b, position, "ocr"))
    return found
