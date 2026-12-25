"""Building -> prisms the viewer draws as they are."""
import math
from .model import Building, Heights

def _spans(wall, cuts):
    """Split each straight run of the path at the opening edges."""
    start = 0.0
    for a, b in zip(wall.path, wall.path[1:]):
        length = math.dist(a, b)
        u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
        marks = sorted({0.0, length, *(c - start for c in cuts if 0 < c - start < length)})
        for s0, s1 in zip(marks, marks[1:]):
            yield a, u, s0, s1, start + (s0 + s1) / 2
        start += length

def _corner_reach(wall, end, walls):
    """How far to run past a shared end so that the outer corner is solid."""
    e, inner = wall.path[end], wall.path[1 if end == 0 else -2]
    u = (e[0] - inner[0], e[1] - inner[1])
    for other in walls:
        for j in (0, -1):
            if other is wall or math.dist(other.path[j], e) > 0.001:
                continue
            f = other.path[1 if j == 0 else -2]
            v = (f[0] - e[0], f[1] - e[1])
            if abs(u[0] * v[1] - u[1] * v[0]) > 0.2 * math.hypot(*u) * math.hypot(*v):
                return other.thickness / 2
    return 0.0

def wall_boxes(building: Building, heights: Heights) -> list[dict]:
    boxes = []
    for wall in building.walls:
        openings = [o for o in building.openings if o.wall_id == wall.id]
        cuts = [c for o in openings for c in (o.offset, o.offset + o.width)]
        h = wall.thickness / 2
        for a, u, s0, s1, middle in _spans(wall, cuts):
            n = (-u[1] * h, u[0] * h)
            if a == wall.path[0] and s0 == 0:
                s0 -= _corner_reach(wall, 0, building.walls)
            if math.dist((a[0] + u[0] * s1, a[1] + u[1] * s1), wall.path[-1]) < 1e-9:
                s1 += _corner_reach(wall, -1, building.walls)
            p, q = (a[0] + u[0] * s0, a[1] + u[1] * s0), (a[0] + u[0] * s1, a[1] + u[1] * s1)
            footprint = [(p[0] + n[0], p[1] + n[1]), (q[0] + n[0], q[1] + n[1]),
                         (q[0] - n[0], q[1] - n[1]), (p[0] - n[0], p[1] - n[1])]
            o = next((o for o in openings if o.offset < middle < o.offset + o.width), None)
            if o is None:
                parts = [(0, heights.wall, "glass" if wall.glazed else "wall")]
            elif o.kind == "door":
                parts = [(heights.door, heights.wall, "wall")]
            else:
                parts = [(0, heights.sill, "wall"), (heights.sill, heights.head, "glass"),
                         (heights.head, heights.wall, "wall")]
            boxes += [{"footprint": footprint, "z0": z0, "z1": z1, "wall_id": wall.id, "kind": kind}
                      for z0, z1, kind in parts if z1 - z0 > 1e-6]
    return boxes
