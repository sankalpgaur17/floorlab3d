"""Several drawings on one sheet: which are floor plans, and how they stack."""
import math
import re
from collections import Counter
from shapely.geometry import LineString
from shapely.ops import unary_union
from .model import Drawing, LayerMap

GAP = 0.45            # wall lines closer than this belong to the same drawing
FLOORS = [(r"basement|cellar", -1), (r"stilt|ground|parking", 0), (r"first|1st", 1), (r"second|2nd", 2),
          (r"third|3rd", 3), (r"fourth|4th", 4), (r"fifth|5th", 5), (r"typical", 6),
          (r"terrace|roof", 90)]
NOT_A_FLOOR = r"elevation|section|detail|compound|site|key|location|drain|electr"

def floor_level(text: str) -> int | None:
    """The storey a title names, or None when the text is not a floor plan's title."""
    t = " ".join(text.lower().split())
    if "plan" not in t or len(t) > 70 or re.search(NOT_A_FLOOR, t):
        return None
    return next((level for pattern, level in FLOORS if re.search(rf"\b(?:{pattern})\b", t)), None)

def _same_drawing(a, b):
    """Their boxes share a good part of the smaller one, not just a corner."""
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return w > 0 and h > 0 and w * h >= 0.1 * smaller

def drawing_boxes(drawing: Drawing, layers: LayerMap) -> list[tuple]:
    """Bounding boxes of the separate drawings made of wall and window lines."""
    chosen = {*layers.walls, *layers.windows}
    lines = [s for s in drawing.segments if s.group in chosen and s.a != s.b]
    if not lines:
        return []
    xs, ys = zip(*(p for s in lines for p in (s.a, s.b)))
    frame = 0.6 * max(max(xs) - min(xs), max(ys) - min(ys))      # a sheet border is this long
    parts = unary_union([LineString([s.a, s.b]).buffer(GAP, cap_style="square")
                         for s in lines if math.dist(s.a, s.b) < frame])
    boxes = [p.bounds for p in getattr(parts, "geoms", [parts]) if not p.is_empty]
    # a hollow frame or table around several drawings is not a drawing itself
    real = [b for b in boxes if b[2] - b[0] > 5 and b[3] - b[1] > 5]
    holds = lambda a, b: a[0] < (b[0] + b[2]) / 2 < a[2] and a[1] < (b[1] + b[3]) / 2 < a[3]
    boxes = [a for a in boxes if sum(b != a and holds(a, b) for b in real) < 2]
    merged = True
    while merged:                                # pieces of one plan overlap each other
        merged = False
        for i, a in enumerate(boxes):
            j = next((j for j in range(i + 1, len(boxes)) if _same_drawing(a, boxes[j])), None)
            if j is not None:
                b = boxes.pop(j)
                boxes[i] = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))
                merged = True
                break
    return [(a + GAP, b + GAP, c - GAP, d - GAP) for a, b, c, d in boxes]      # without the joining margin

def find_floors(drawing: Drawing, layers: LayerMap) -> list[dict]:
    """Floor plans named by their titles. Empty when the file is simply one plan."""
    titles = [(floor_level(l.text), l) for l in drawing.labels]
    titles = [(level, l) for level, l in titles if level is not None]
    if not titles:
        return []
    boxes = drawing_boxes(drawing, layers)
    found = {}
    for level, label in titles:
        x, y = label.pos
        # a title sits under its drawing, or just inside its bottom edge
        near = [(y - b[1] if y > b[1] else b[1] - y, b) for b in boxes
                if b[0] - 3 <= x <= b[2] + 3 and b[1] - 6 <= y <= b[1] + 2.5]
        if not near:
            continue
        box = min(near)[1]
        size = (box[2] - box[0]) * (box[3] - box[1])
        if level not in found or size > found[level][0]:        # a small site plan also says "plan"
            found[level] = (size, box, " ".join(label.text.split()))
    floors, above = [], None
    for level in sorted(found):
        _, box, name = found[level]
        above = level if above is None else above + 1
        floors.append({"name": name, "level": above if level == 90 else level,
                       "area": [box[0] - 0.05, box[1] - 0.05, box[2] + 0.05, box[3] + 0.05],
                       "terrace": level == 90})
    return floors

def align(base: list, points: list) -> tuple[float, float]:
    """The shift that lays the most wall ends of one floor on those of the floor below."""
    if not base or not points:
        return (0.0, 0.0)
    step = 0.1
    votes = Counter((round((bx - x) / step), round((by - y) / step)) for bx, by in base for x, y in points)
    score = lambda k: sum(votes.get((k[0] + i, k[1] + j), 0) for i in (-1, 0, 1) for j in (-1, 0, 1))
    best = max(votes, key=lambda k: (score(k), votes[k], -abs(k[0]) - abs(k[1])))
    near = [(bx - x, by - y) for bx, by in base for x, y in points
            if abs((bx - x) / step - best[0]) <= 1.5 and abs((by - y) / step - best[1]) <= 1.5]
    return (sum(d[0] for d in near) / len(near), sum(d[1] for d in near) / len(near))

def outline(walls: list) -> list[list]:
    """The ground each floor covers, for its slab."""
    shapes = [LineString(w.path).buffer(w.thickness / 2 + 1.2, join_style="mitre") for w in walls]
    covered = unary_union(shapes).buffer(-1.2, join_style="mitre")
    return [list(p.exterior.coords)[:-1] for p in getattr(covered, "geoms", [covered]) if not p.is_empty]
