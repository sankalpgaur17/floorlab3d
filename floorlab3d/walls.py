"""Pairs of wall faces -> wall pieces. Nothing is created without two faces."""
import math
from dataclasses import dataclass, field
from .model import Drawing, LayerMap, Note, Wall

MIN_T, MAX_T = 0.05, 0.40
TOL = 0.002
MIN_OVERLAP = 0.10
MAX_LEFTOVER = 0.45
ANGLE_TOL = math.radians(0.5)

def inside(area, p):
    return area is None or (area[0] <= p[0] <= area[2] and area[1] <= p[1] <= area[3])

def direction(a, b):
    ang = math.atan2(b[1] - a[1], b[0] - a[0]) % math.pi
    return ang - math.pi if ang > math.pi - ANGLE_TOL / 2 else ang

def dot(a, b):
    return a[0] * b[0] + a[1] * b[1]

@dataclass
class Line:
    u: tuple; n: tuple; off: float; t0: float; t1: float
    ids: list
    used: list = field(default_factory=list)

def subtract(intervals, taken):
    for a, b in taken:
        intervals = [(x, y) for p, q in intervals for x, y in ((p, min(q, a)), (max(p, b), q)) if y - x > TOL]
    return intervals

def is_cap(seg, segs):
    """A short line closing the end of two faces."""
    length = math.dist(seg.a, seg.b)
    if not MIN_T - TOL <= length <= MAX_T + TOL:
        return False
    ang = direction(seg.a, seg.b)
    sides = []
    for end in (seg.a, seg.b):
        found = set()
        for o in segs:
            if o is seg:
                continue
            for p, q in ((o.a, o.b), (o.b, o.a)):
                if math.dist(p, end) <= TOL and abs(abs(direction(o.a, o.b) - ang) - math.pi / 2) < math.radians(5):
                    cross = (seg.b[0] - seg.a[0]) * (q[1] - p[1]) - (seg.b[1] - seg.a[1]) * (q[0] - p[0])
                    found.add(cross > 0)
        sides.append(found)
    return bool(sides[0] & sides[1])

def merged_lines(segs):
    """Cluster by direction, then join duplicate and overlapping collinear segments."""
    items = sorted(((direction(s.a, s.b), s) for s in segs), key=lambda x: x[0])
    clusters = []
    for ang, s in items:
        if clusters and ang - clusters[-1][-1][0] <= ANGLE_TOL:
            clusters[-1].append((ang, s))
        else:
            clusters.append([(ang, s)])
    for cluster in clusters:
        weight = sum(math.dist(s.a, s.b) for _, s in cluster)
        ang = sum(a * math.dist(s.a, s.b) for a, s in cluster) / weight
        u, n = (math.cos(ang), math.sin(ang)), (-math.sin(ang), math.cos(ang))
        raw = []
        for _, s in cluster:
            t0, t1 = sorted((dot(s.a, u), dot(s.b, u)))
            raw.append(Line(u, n, (dot(s.a, n) + dot(s.b, n)) / 2, t0, t1, [s.id]))
        raw.sort(key=lambda l: l.off)
        same_offset = []
        for l in raw:
            if same_offset and l.off - same_offset[-1][-1].off <= TOL:
                same_offset[-1].append(l)
            else:
                same_offset.append([l])
        lines = []
        for group in same_offset:
            group.sort(key=lambda l: l.t0)
            current = group[0]
            for l in group[1:]:
                if l.t0 <= current.t1 + TOL:
                    current.t1 = max(current.t1, l.t1)
                    current.ids += l.ids
                else:
                    lines.append(current)
                    current = l
            lines.append(current)
        yield lines

def straight_pieces(segs):
    pieces, notes = [], []
    for lines in merged_lines(segs):
        pairs = []
        for i, a in enumerate(lines):
            for b in lines[i + 1:]:
                sep = abs(b.off - a.off)
                lo, hi = max(a.t0, b.t0), min(a.t1, b.t1)
                if MIN_T - TOL <= sep <= MAX_T + TOL and hi - lo >= MIN_OVERLAP:
                    pairs.append((sep, lo, hi, a, b))
        for sep, lo, hi, a, b in sorted(pairs, key=lambda p: (p[0], p[1])):
            for t0, t1 in subtract([(lo, hi)], a.used + b.used):
                if t1 - t0 < MIN_T:
                    continue
                a.used.append((t0, t1))
                b.used.append((t0, t1))
                mid = (a.off + b.off) / 2
                ends = [(a.u[0] * t + a.n[0] * mid, a.u[1] * t + a.n[1] * mid) for t in (t0, t1)]
                pieces.append(Wall("", ends, sep, a.ids + b.ids))
        for l in lines:
            length = l.t1 - l.t0
            left = subtract([(l.t0, l.t1)], l.used)
            if (not l.used and length > TOL) or any(y - x > MAX_LEFTOVER for x, y in left):
                notes.append(Note("unused_line", "A wall-layer line has no matching second face.", list(l.ids)))
    return pieces, notes

def extend_to_junctions(pieces):
    """Run each end on to the centre line of the wall it butts against."""
    moves = {}
    for i, p in enumerate(pieces):
        for end in (0, 1):
            e, other_end = p.path[end], p.path[1 - end]
            u = ((e[0] - other_end[0]) / p.length, (e[1] - other_end[1]) / p.length)
            best = None
            for j, q in enumerate(pieces):
                if i == j:
                    continue
                v = ((q.path[1][0] - q.path[0][0]) / q.length, (q.path[1][1] - q.path[0][1]) / q.length)
                cross = u[0] * v[1] - u[1] * v[0]
                if abs(cross) < 0.2:
                    continue
                w = (q.path[0][0] - e[0], q.path[0][1] - e[1])
                run = (w[0] * v[1] - w[1] * v[0]) / cross      # along p, outwards
                along = (w[0] * u[1] - w[1] * u[0]) / cross    # along q from its start
                reach = q.thickness * 0.5 / abs(cross) + 0.02
                if abs(run) <= reach and -p.thickness - 0.02 <= along <= q.length + p.thickness + 0.02:
                    if best is None or abs(run) < abs(best):
                        best = run
            if best is not None:
                moves[i, end] = (e[0] + u[0] * best, e[1] + u[1] * best)
    for (i, end), point in moves.items():
        pieces[i].path[end] = point

def curved_pieces(arcs):
    pieces, notes, used = [], [], set()
    pairs = []
    for i, a in enumerate(arcs):
        for b in arcs[i + 1:]:
            sep = abs(a.radius - b.radius)
            if math.dist(a.center, b.center) <= 0.005 and MIN_T - TOL <= sep <= MAX_T + TOL:
                pairs.append((sep, a, b))
    for sep, a, b in sorted(pairs, key=lambda p: p[0]):
        if a.id in used or b.id in used:
            continue
        offset = (b.start_deg - a.start_deg + 180) % 360 - 180
        lo, hi = max(0.0, offset), min(a.sweep, offset + b.sweep)
        if hi - lo <= 1:
            continue
        used |= {a.id, b.id}
        r = (a.radius + b.radius) / 2
        step = math.degrees(2 * math.acos(max(-1.0, 1 - TOL / r)))
        n = max(1, math.ceil((hi - lo) / step))
        path = []
        for k in range(n + 1):
            ang = math.radians(a.start_deg + lo + (hi - lo) * k / n)
            path.append((a.center[0] + r * math.cos(ang), a.center[1] + r * math.sin(ang)))
        pieces.append(Wall("", path, sep, [a.id, b.id]))
    for a in arcs:
        if a.id not in used:
            notes.append(Note("unused_line", "A wall-layer curve has no matching second face.", [a.id]))
    return pieces, notes

def find_wall_pieces(drawing: Drawing, layers: LayerMap) -> tuple[list[Wall], list[Note]]:
    wanted = set(layers.walls)
    segs = [s for s in drawing.segments if s.group in wanted and math.dist(s.a, s.b) > TOL
            and inside(layers.area, ((s.a[0] + s.b[0]) / 2, (s.a[1] + s.b[1]) / 2))]
    arcs = [a for a in drawing.arcs if a.group in wanted and inside(layers.area, a.point(a.start_deg + a.sweep / 2))]
    faces = [s for s in segs if not is_cap(s, segs)]
    pieces, notes = straight_pieces(faces)
    extend_to_junctions(pieces)
    for p in [p for p in pieces if p.length <= TOL]:     # a stub trimmed away entirely
        notes.append(Note("unused_line", "A very short piece of wall could not be placed.", p.source_ids))
        pieces.remove(p)
    curved, curve_notes = curved_pieces(arcs)
    pieces += curved
    for i, p in enumerate(pieces):
        p.id = f"w{i}"
    return pieces, notes + curve_notes
