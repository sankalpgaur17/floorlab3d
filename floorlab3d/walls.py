"""Pairs of wall faces -> wall pieces. Nothing is created without two faces."""
import bisect
import math
from dataclasses import dataclass, field
from shapely.geometry import LineString, box as shapely_box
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

def cell(p):
    return (math.floor(p[0] / 0.01), math.floor(p[1] / 0.01))

def index_ends(segs):
    ends = {}
    for s in segs:
        for p, q in ((s.a, s.b), (s.b, s.a)):
            ends.setdefault(cell(p), []).append((s, p, q))
    return ends

def is_cap(seg, ends):
    """A short line closing the end of two faces."""
    length = math.dist(seg.a, seg.b)
    if not MIN_T - TOL <= length <= MAX_T + TOL:
        return False
    ang = direction(seg.a, seg.b)
    sides = []
    for end in (seg.a, seg.b):
        cx, cy = cell(end)
        found = set()
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for o, p, q in ends.get((cx + dx, cy + dy), ()):
                    if o is not seg and math.dist(p, end) <= TOL and \
                            abs(abs(direction(o.a, o.b) - ang) - math.pi / 2) < math.radians(5):
                        cross = (seg.b[0] - seg.a[0]) * (q[1] - p[1]) - (seg.b[1] - seg.a[1]) * (q[0] - p[0])
                        found.add(cross > 0)
        sides.append(found)
    return bool(sides[0] & sides[1])

def clusters_by_direction(segs):
    """Lines share a direction only if rotating to it moves their ends by no more than a few mm."""
    refs, clusters = [], []
    for s in sorted(segs, key=lambda s: -math.dist(s.a, s.b)):      # longest set the direction
        ang = direction(s.a, s.b)
        allowed = min(ANGLE_TOL, max(1e-5, 2 * TOL / math.dist(s.a, s.b)))
        i = bisect.bisect_left(refs, (ang,))
        near = [refs[j] for j in (i - 1, i) if 0 <= j < len(refs) and abs(refs[j][0] - ang) <= allowed]
        if near:
            clusters[min(near, key=lambda r: abs(r[0] - ang))[1]].append(s)
        else:
            refs.insert(i, (ang, len(clusters)))
            clusters.append([s])
    for cluster in clusters:
        yield direction(cluster[0].a, cluster[0].b), cluster

def merged_lines(segs):
    """Join duplicate and overlapping collinear segments, one list per direction, in offset order."""
    for ang, cluster in clusters_by_direction(segs):
        u, n = (math.cos(ang), math.sin(ang)), (-math.sin(ang), math.cos(ang))
        raw = []
        for s in cluster:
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
        lines.sort(key=lambda l: l.off)
        yield lines

def stacks(lines, pairs):
    """Runs of faces each within wall distance of the next."""
    above = {}
    for sep, lo, hi, i, j in pairs:
        if i not in above or sep < above[i][0]:
            above[i] = (sep, j)
    followers = {j for _, j in above.values()}
    seen = set()
    for i in range(len(lines)):
        if i in followers or i not in above:
            continue
        chain = [i]
        while chain[-1] in above and above[chain[-1]][1] not in seen:
            chain.append(above[chain[-1]][1])
            seen.add(chain[-1])
        yield chain

def straight_pieces(segs):
    pieces, notes = [], []

    def emit(a, b, sep, t0, t1):
        mid = (a.off + b.off) / 2
        ends = [(a.u[0] * t + a.n[0] * mid, a.u[1] * t + a.n[1] * mid) for t in (t0, t1)]
        pieces.append(Wall("", ends, sep, a.ids + b.ids))

    for lines in merged_lines(segs):
        pairs = []
        for i, a in enumerate(lines):
            for j in range(i + 1, len(lines)):
                b = lines[j]
                sep = b.off - a.off
                if sep > MAX_T + TOL:
                    break
                lo, hi = max(a.t0, b.t0), min(a.t1, b.t1)
                if sep >= MIN_T - TOL and hi - lo >= MIN_OVERLAP:
                    pairs.append((sep, lo, hi, i, j))
        for chain in stacks(lines, pairs):
            if len(chain) < 3:
                continue
            members = [lines[k] for k in chain]
            ids = [x for l in members for x in l.ids]
            gaps = [b.off - a.off for a, b in zip(members, members[1:])]
            lo, hi = max(l.t0 for l in members), min(l.t1 for l in members)
            total = members[-1].off - members[0].off
            if len(chain) == 4 and gaps[1] < min(gaps[0], gaps[2]) and gaps[1] <= 0.15 \
                    and total <= MAX_T + TOL and hi - lo >= MIN_OVERLAP:
                emit(members[0], members[-1], total, lo, hi)
                for l in members:
                    l.used.append((lo, hi))
                notes.append(Note("cavity_wall", f"Four faces were read as one cavity wall {total * 1000:.0f} mm "
                                                 "thick. Check it.", ids))
            elif len(chain) >= 4 and max(gaps) - min(gaps) <= 0.1 * max(gaps):
                for l in members:
                    l.used.append((l.t0, l.t1))
                notes.append(Note("repeating_lines", "Evenly spaced lines (stairs or hatching?) were not read "
                                                     "as walls.", ids))
            else:
                notes.append(Note("close_lines", f"{len(chain)} lines run close together here. Check the walls "
                                                 "read from them.", ids))
        for sep, lo, hi, i, j in sorted(pairs, key=lambda p: (p[0], p[1])):
            a, b = lines[i], lines[j]
            for t0, t1 in subtract([(lo, hi)], a.used + b.used):
                if t1 - t0 < MIN_T:
                    continue
                a.used.append((t0, t1))
                b.used.append((t0, t1))
                emit(a, b, sep, t0, t1)
        for l in lines:
            length = l.t1 - l.t0
            left = subtract([(l.t0, l.t1)], l.used)
            if (not l.used and length > TOL) or any(y - x > MAX_LEFTOVER for x, y in left):
                notes.append(Note("unused_line", "A wall-layer line has no matching second face.", list(l.ids)))
    return pieces, notes

def loose_caps(caps, pieces):
    """Short closing lines that closed no wall, such as the sides of a column."""
    ends = {}
    for p in pieces:
        for e in p.path:
            ends.setdefault(cell(e), []).append(e)
    loose = []
    for c in caps:
        mid = ((c.a[0] + c.b[0]) / 2, (c.a[1] + c.b[1]) / 2)
        cx, cy = cell(mid)
        if not any(math.dist(mid, e) <= 0.02 for dx in range(-2, 3) for dy in range(-2, 3)
                   for e in ends.get((cx + dx, cy + dy), ())):
            loose.append(c.id)
    return [Note("unused_line", "Short wall-layer lines (a column or stub?) were not built.", loose)] if loose else []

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

def without_repeats(arcs):
    """Drop curves lying on top of one another, keeping their ids."""
    kept = []
    for a in sorted(arcs, key=lambda a: -a.sweep):
        for k in kept:
            offset = (a.start_deg - k[0].start_deg + 1) % 360 - 1
            if math.dist(a.center, k[0].center) <= 0.005 and abs(a.radius - k[0].radius) <= TOL \
                    and offset + a.sweep <= k[0].sweep + 1:
                k[1].append(a.id)
                break
        else:
            kept.append((a, [a.id]))
    return kept

def curved_pieces(arcs):
    kept = without_repeats(arcs)
    ids = {a.id: same for a, same in kept}
    arcs = [a for a, _ in kept]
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
        pieces.append(Wall("", path, sep, ids[a.id] + ids[b.id]))
        if max(a.sweep, b.sweep) - (hi - lo) > 5:
            notes.append(Note("unused_line", "Part of a curved wall has only one face and was not built.",
                              ids[a.id] + ids[b.id]))
    for a in arcs:
        if a.id not in used:
            notes.append(Note("unused_line", "A wall-layer curve has no matching second face.", ids[a.id]))
    return pieces, notes

def find_wall_pieces(drawing: Drawing, layers: LayerMap) -> tuple[list[Wall], list[Note]]:
    wanted = set(layers.walls)
    region = shapely_box(*layers.area) if layers.area else None
    segs = [s for s in drawing.segments if s.group in wanted and math.dist(s.a, s.b) > TOL
            and (region is None or region.intersects(LineString([s.a, s.b])))]
    arcs = [a for a in drawing.arcs if a.group in wanted
            and any(inside(layers.area, a.point(a.start_deg + a.sweep * i / 8)) for i in range(9))]
    ends = index_ends(segs)
    faces, caps = [], []
    for s in segs:
        (caps if is_cap(s, ends) else faces).append(s)
    pieces, notes = straight_pieces(faces)
    notes += loose_caps(caps, pieces)
    extend_to_junctions(pieces)
    for p in [p for p in pieces if p.length <= TOL]:     # a stub trimmed away entirely
        notes.append(Note("unused_line", "A very short piece of wall could not be placed.", p.source_ids))
        pieces.remove(p)
    curved, curve_notes = curved_pieces(arcs)
    pieces += curved
    for i, p in enumerate(pieces):
        p.id = f"w{i}"
    return pieces, notes + curve_notes
