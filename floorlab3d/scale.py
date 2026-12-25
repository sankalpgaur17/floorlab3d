"""Points on paper -> metres."""
import math
from dataclasses import replace
from statistics import median
from .model import Drawing

TOLERANCE = 0.01

def solve_scale(dims) -> tuple[float | None, list[str]]:
    """Points per metre from all readings, and the ids that disagree."""
    ratios = {d.id: math.dist(d.p1, d.p2) / d.value for d in dims if d.value}
    if not ratios:
        return None, []
    middle = median(ratios.values())
    flagged = [i for i, r in ratios.items() if abs(r - middle) > TOLERANCE * middle]
    agreeing = [r for i, r in ratios.items() if i not in flagged]
    if len(ratios) > 1 and len(agreeing) * 2 <= len(ratios):
        return None, flagged
    return median(agreeing), flagged

def apply_scale(drawing: Drawing, points_per_metre: float) -> Drawing:
    k = 1.0 / points_per_metre
    p = lambda v: (v[0] * k, v[1] * k)
    return replace(
        drawing, units_per_metre=points_per_metre,
        segments=[replace(s, a=p(s.a), b=p(s.b)) for s in drawing.segments],
        arcs=[replace(a, center=p(a.center), radius=a.radius * k) for a in drawing.arcs],
        labels=[replace(l, pos=p(l.pos), size=l.size * k) for l in drawing.labels],
        dimensions=[replace(d, p1=p(d.p1), p2=p(d.p2), text_pos=p(d.text_pos)) for d in drawing.dimensions],
        marks=[p(m) for m in drawing.marks])
