"""Which drawing groups hold walls, doors and windows. A guess the user confirms."""
import math
import re
from .model import Drawing, LayerMap

def guess_styles(drawing: Drawing) -> LayerMap:
    """PDF groups are line styles: heaviest is walls, styles with swings are doors."""
    groups = [g for g in drawing.groups if not g.endswith(" dashed")]
    strokes = [g for g in groups if g.startswith("w")]
    dark = [g for g in groups if g.startswith("fill ") and sum(int(g[i:i + 2], 16) for i in (6, 8, 10)) < 384]
    if not groups:
        return LayerMap([], [], [])
    walls = dark + ([max(strokes, key=lambda g: float(g.split()[0][1:]))] if strokes else [])
    walls = walls or groups[:1]
    doors = sorted({a.group for a in drawing.arcs} - set(walls))
    ticks = {s.group for s in drawing.segments for d in drawing.dimensions
             if any(math.dist(p, ((s.a[0] + s.b[0]) / 2, (s.a[1] + s.b[1]) / 2)) < 1 for p in (d.p1, d.p2))}
    windows = [g for g in groups if g not in walls and g not in doors and g not in ticks]
    return LayerMap(walls, doors, windows)

def guess_layers(drawing: Drawing) -> LayerMap:
    def match(pattern):
        return [g for g in drawing.groups if g not in drawing.hidden and re.search(pattern, g, re.I)]
    outlined = [g for g, _ in drawing.outlines]
    rooms = [g for g in match(r"area|room") if outlined.count(g) >= 2]
    rooms = [max(rooms, key=outlined.count)] if rooms else []
    return LayerMap(match(r"wall"), match(r"door"), match(r"glaz|window|(^|[-_ ])win($|[-_ ])"), rooms=rooms)
