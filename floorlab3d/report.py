"""How far the model is from the drawing."""
import math
from dataclasses import asdict
from .model import Building, Drawing, Heights
from .openings import project

def face_offset(drawing: Drawing, building: Building) -> float:
    segments = {s.id: s for s in drawing.segments}
    arcs = {a.id: a for a in drawing.arcs}
    worst = 0.0
    for w in building.walls:
        if w.glazed:          # its panes sit inside it by design
            continue
        for i in w.source_ids:
            if s := segments.get(i):
                if len(w.path) == 2:        # distance to the wall's line, ends included
                    a, b = w.path
                    ux, uy = (b[0] - a[0]) / w.length, (b[1] - a[1]) / w.length
                    for p in (s.a, s.b):
                        off = abs(ux * (p[1] - a[1]) - uy * (p[0] - a[0]))
                        worst = max(worst, abs(off - w.thickness / 2))
            elif a := arcs.get(i):
                off = project(w, a.point(a.start_deg + a.sweep / 2))[1]
                worst = max(worst, abs(off - w.thickness / 2))
    return worst

def make_report(drawing: Drawing, building: Building, heights: Heights) -> dict:
    mismatches = []
    for d in drawing.dimensions:
        measured = math.dist(d.p1, d.p2)
        if d.value and abs(measured - d.value) > 0.01 * d.value:
            mismatches.append({"id": d.id, "written_m": round(d.value, 4), "drawn_m": round(measured, 4)})
    return {
        "walls": sum(not w.glazed for w in building.walls),
        "glass_walls": sum(w.glazed for w in building.walls),
        "doors": sum(o.kind == "door" for o in building.openings),
        "windows": sum(o.kind == "window" for o in building.openings),
        "max_face_offset_m": round(face_offset(drawing, building), 4),
        "dimension_mismatches": mismatches,
        "unused_lines": sum(n.code == "unused_line" for n in building.notes),
        "notes": [asdict(n) for n in building.notes],
        "assumed_heights": asdict(heights),
    }
