"""Which drawing groups hold walls, doors and windows. A guess the user confirms."""
import math
import re
from .model import Drawing, LayerMap

def guess_styles(drawing: Drawing) -> LayerMap:
    """PDF groups are line styles: heaviest is walls, styles with swings are doors."""
    width = lambda g: float(g.split()[0][1:])
    groups = drawing.groups
    if not groups:
        return LayerMap([], [], [])
    walls = [max(groups, key=width)]
    doors = sorted({a.group for a in drawing.arcs} - set(walls))
    ticks = {s.group for s in drawing.segments for d in drawing.dimensions
             if any(math.dist(p, ((s.a[0] + s.b[0]) / 2, (s.a[1] + s.b[1]) / 2)) < 1 for p in (d.p1, d.p2))}
    windows = [g for g in groups if g not in walls and g not in doors and g not in ticks]
    return LayerMap(walls, doors, windows)

def guess_layers(drawing: Drawing) -> LayerMap:
    def match(pattern):
        return [g for g in drawing.groups if re.search(pattern, g, re.I)]
    return LayerMap(match(r"wall"), match(r"door"), match(r"glaz|window|(^|[-_ ])win($|[-_ ])"))
