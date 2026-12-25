"""Doors and windows, and joining the wall pieces either side of them."""
import math
from dataclasses import dataclass
from shapely.geometry import LineString
from .model import Drawing, LayerMap, Note, Opening, Wall, opening_center
from shapely.ops import unary_union
from .walls import MAX_T, MIN_T, TOL, dot, inside, merged_lines

SLACK = 0.05          # how far a symbol may sit off a wall face
MAX_GAP = 4.0         # wider breaks are separate walls, not a gap worth reporting
CORNER_REACH = 1.6    # widest door looked for between a wall end and a corner
MIN_GLASS = 0.5       # shortest run read as a glass wall

@dataclass
class Symbol:
    kind: str
    points: list          # arcs: hinge and both swing ends
    ids: list
    hinge: tuple | None = None
    used: bool = False

    @property
    def middle(self):
        xs, ys = zip(*self.points)
        return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)

def _within(box, p, m=0.01):
    return box[0] - m <= p[0] <= box[2] + m and box[1] - m <= p[1] <= box[3] + m

def _same_window(s, o):
    """Touching lines, or parallel lines lying alongside one another."""
    a, b = LineString([s.a, s.b]), LineString([o.a, o.b])
    gap = a.distance(b)
    if gap <= 0.02:
        return True
    if gap > 0.25 or a.length < 1e-9 or b.length < 1e-9:
        return False
    u = ((s.b[0] - s.a[0]) / a.length, (s.b[1] - s.a[1]) / a.length)
    v = ((o.b[0] - o.a[0]) / b.length, (o.b[1] - o.a[1]) / b.length)
    if abs(u[0] * v[1] - u[1] * v[0]) > 0.05:
        return False
    lo, hi = sorted((dot((o.a[0] - s.a[0], o.a[1] - s.a[1]), u), dot((o.b[0] - s.a[0], o.b[1] - s.a[1]), u)))
    return min(hi, a.length) - max(lo, 0) > 0.5 * min(a.length, b.length)

def find_symbols(d: Drawing, layers: LayerMap) -> list[Symbol]:
    out, hinges = [], []
    for a in d.arcs:
        if a.group in layers.doors and 0.5 <= a.radius <= 1.5 and 45 <= a.sweep <= 135:
            out.append(Symbol("door", [a.point(a.start_deg), a.point(a.end_deg)], [a.id], hinge=a.center))
            hinges.append(a.center)
    boxes = []
    for b in d.blocks:
        if b.group in layers.windows:
            out.append(Symbol("window", b.points, [b.id]))
            boxes.append(b.bbox)
        elif b.group in layers.doors and not any(_within(b.bbox, h) for h in hinges):
            out.append(Symbol("door", b.points, [b.id]))
    clusters = []          # (symbol, its lines)
    for s in d.segments:
        if s.group not in layers.windows:
            continue
        if any(_within(box, s.a) and _within(box, s.b) for box in boxes):
            continue
        near = [c for c in clusters if any(_same_window(s, o) for o in c[1])]
        merged, members = Symbol("window", [s.a, s.b], [s.id]), [s]
        for c in near:
            merged.points += c[0].points
            merged.ids += c[0].ids
            members += c[1]
            clusters.remove(c)
        clusters.append((merged, members))
    clusters = [c[0] for c in clusters]
    out += clusters
    return [s for s in out if inside(layers.area, s.middle)]

def project(wall: Wall, p):
    """(distance along the wall, distance off its centre line)"""
    best, run = None, 0.0
    last = len(wall.path) - 2
    for i, (a, b) in enumerate(zip(wall.path, wall.path[1:])):
        length = math.dist(a, b)
        u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
        v = (p[0] - a[0], p[1] - a[1])
        s = dot(v, u)
        if i > 0:
            s = max(s, 0)
        if i < last:
            s = min(s, length)
        off = math.dist(v, (u[0] * s, u[1] * s))
        if best is None or off < best[1]:
            best = (run + s, off)
        run += length
    return best

def extent(wall: Wall, sym: Symbol):
    """Span of the symbol along the wall, or None when it does not sit in it."""
    reach = wall.thickness / 2 + SLACK
    if sym.hinge is not None:
        h, hoff = project(wall, sym.hinge)
        tip, toff = min((project(wall, p) for p in sym.points), key=lambda x: x[1])
        if hoff > reach or toff > reach:
            return None
        return tuple(sorted((h, tip)))
    projected = [project(wall, p) for p in sym.points]
    near = [s for s, off in projected if off <= reach]
    if len(near) < max(2, len(projected) // 2):
        return None
    return (min(near), max(near))

def symbol_in(wall, symbols, lo, hi):
    """First unused symbol sitting between lo and hi along the wall."""
    for sym in symbols:
        if sym.used:
            continue
        span = extent(wall, sym)
        if span and span[0] >= lo - 0.1 and span[1] <= hi + 0.1 and span[1] - span[0] > 0.2:
            return sym
    return None

def _axis(wall):
    a, b = wall.path[0], wall.path[-1]
    length = math.dist(a, b)
    u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
    if u[0] < -1e-6 or (abs(u[0]) <= 1e-6 and u[1] < 0):
        u = (-u[0], -u[1])
    return u

def collinear_groups(pieces):
    groups = []
    for p in pieces:
        u = _axis(p)
        for g in groups:
            v, ref = g["u"], g["ref"]
            off = abs((ref[0] - p.path[0][0]) * -v[1] + (ref[1] - p.path[0][1]) * v[0])
            if abs(u[0] * v[1] - u[1] * v[0]) < 0.01 and off < 0.005 and abs(g["t"] - p.thickness) < 0.005:
                g["pieces"].append(p)
                break
        else:
            groups.append({"u": u, "ref": p.path[0], "t": p.thickness, "pieces": [p]})
    return groups

def attach_openings(pieces: list[Wall], drawing: Drawing, layers: LayerMap):
    symbols = find_symbols(drawing, layers)
    notes, spans = [], []          # spans: (wall, start point, end point, symbol)
    walls = [p for p in pieces if len(p.path) > 2]
    for g in collinear_groups([p for p in pieces if len(p.path) == 2]):
        u = g["u"]
        along = lambda pt: dot(pt, u)
        for p in g["pieces"]:
            p.path.sort(key=along)
        ordered = sorted(g["pieces"], key=lambda p: along(p.path[0]))
        current = ordered[0]
        for nxt in ordered[1:]:
            t0, t1 = along(current.path[-1]), along(nxt.path[0])
            gap = t1 - t0
            probe = Wall("", [current.path[0], nxt.path[-1]], current.thickness)
            lo, hi = project(probe, current.path[-1])[0], project(probe, nxt.path[0])[0]
            crossed = any(q not in g["pieces"] and gap <= q.thickness + 0.02
                          and project(q, current.path[-1])[1] <= q.thickness + 0.02
                          and project(q, nxt.path[0])[1] <= q.thickness + 0.02 for q in pieces)
            sym = None if gap <= 0.01 or crossed else symbol_in(probe, symbols, lo, hi)
            if gap <= 0.01 or crossed or sym:
                if sym:
                    sym.used = True
                    spans.append((current, current.path[-1], nxt.path[0], sym))
                for i, (w, a, b, s) in enumerate(spans):
                    if w is nxt:
                        spans[i] = (current, a, b, s)
                current.path = [current.path[0], max(current.path[-1], nxt.path[-1], key=along)]
                current.source_ids += nxt.source_ids
            else:
                if gap <= MAX_GAP:
                    notes.append(Note("gap", f"A {gap:.2f} m break in a wall has no door or window in it. "
                                             "It is left open.", current.source_ids + nxt.source_ids))
                walls.append(current)
                current = nxt
        walls.append(current)

    # a door between a wall end and the corner it stops short of
    loose_doors = any(s.kind == "door" and not s.used for s in symbols)
    for wall in [w for w in walls if loose_doors and len(w.path) == 2]:
        for end in (0, 1):
            e, other = wall.path[end], wall.path[1 - end]
            u = ((e[0] - other[0]) / wall.length, (e[1] - other[1]) / wall.length)
            far = (e[0] + u[0] * CORNER_REACH, e[1] + u[1] * CORNER_REACH)
            hits = []
            for q in walls:
                if q is wall or len(q.path) != 2:
                    continue
                v = _axis(q)
                cross = u[0] * v[1] - u[1] * v[0]
                if abs(cross) < 0.2:
                    continue
                w = (q.path[0][0] - e[0], q.path[0][1] - e[1])
                run = (w[0] * v[1] - w[1] * v[0]) / cross
                point = (e[0] + u[0] * run, e[1] + u[1] * run)
                if q.thickness / 2 + 0.05 < run <= CORNER_REACH and project(q, point)[1] <= 0.01 \
                        and -0.01 <= project(q, point)[0] <= q.length + 0.01:
                    hits.append((run, q, point))
            if not hits:
                continue
            run, q, point = min(hits, key=lambda h: h[0])
            face = (point[0] - u[0] * q.thickness / 2, point[1] - u[1] * q.thickness / 2)
            probe = Wall("", [e, far], wall.thickness)
            sym = symbol_in(probe, symbols, 0, math.dist(e, face))
            if sym:
                sym.used = True
                spans.append((wall, e, face, sym))
                wall.path[end] = point

    for i, w in enumerate(walls):
        w.id = f"w{i}"
    openings = []
    for wall, a, b, sym in spans:
        s0, s1 = sorted((project(wall, a)[0], project(wall, b)[0]))
        openings.append(Opening(f"o{len(openings)}", sym.kind, wall.id, s0, s1 - s0, sym.ids))
    for sym in symbols:           # symbols on walls drawn without a break
        if sym.used:
            continue
        fits = [(w, extent(w, sym)) for w in walls]
        fits = [(w, s) for w, s in fits if s and s[1] - s[0] > 0.2 and s[0] >= -0.05 and s[1] <= w.length + 0.05]
        if not fits:
            notes.append(Note("unattached_opening", f"A {sym.kind} symbol does not sit in any wall.", sym.ids))
            continue
        wall, (s0, s1) = min(fits, key=lambda f: project(f[0], sym.hinge or sym.middle)[1])
        openings.append(Opening(f"o{len(openings)}", sym.kind, wall.id, s0, s1 - s0, sym.ids))
    openings = without_overlaps(openings)
    glass, taken = glass_walls(drawing, layers, {i for o in openings for i in o.source_ids}, walls)
    walls = walls + glass
    # a symbol that turned out to be a glass wall is no longer unexplained
    notes = [n for n in notes if not (n.code == "unattached_opening" and taken & set(n.source_ids))]
    notes += unread_door_parts(drawing, layers, walls, openings)
    return walls, openings, notes

def glass_walls(drawing, layers, used, solid_walls):
    """Long pairs of window-layer lines that sit in no wall: glazed partitions."""
    loose = [s for s in drawing.segments if s.group in layers.windows and s.id not in used
             and math.dist(s.a, s.b) > TOL and inside(layers.area, s.a)]
    walls, taken = [], set()
    # where a wall already stands, window lines are that window's frame
    solid = unary_union([LineString(w.path).buffer(w.thickness / 2 + TOL, cap_style="flat") for w in solid_walls])
    for lines in merged_lines(loose):
        waiting = [l for l in lines if l.t1 - l.t0 >= MIN_GLASS]      # in order of offset
        while waiting:
            first, stack, rest = waiting[0], [waiting[0]], []
            for line in waiting[1:]:
                shared = min(first.t1, line.t1) - max(first.t0, line.t0)
                near = line.off - first.off <= MAX_T + TOL
                (stack if near and shared >= MIN_GLASS else rest).append(line)
            waiting = rest
            last = stack[-1]
            lo, hi = max(first.t0, last.t0), min(first.t1, last.t1)
            thickness = last.off - first.off
            mid = (first.off + last.off) / 2
            ends = [(first.u[0] * t + first.n[0] * mid, first.u[1] * t + first.n[1] * mid) for t in (lo, hi)]
            run = LineString(ends)
            if thickness >= MIN_T - TOL and run.intersection(solid).length < run.length / 2:
                ids = [i for l in stack for i in l.ids]
                walls.append(Wall(f"w{len(solid_walls) + len(walls)}", ends, thickness, ids, glazed=True))
                taken |= set(ids)
    return walls, taken

def without_overlaps(openings):
    """A door drawn twice, or a pair of leaves in one gap, is one opening."""
    kept = []
    for o in sorted(openings, key=lambda o: (o.wall_id, o.offset, -o.width)):
        last = kept[-1] if kept else None
        if last and last.wall_id == o.wall_id and last.kind == o.kind and \
                min(last.offset + last.width, o.offset + o.width) - o.offset > 0.5 * min(last.width, o.width):
            last.width = max(last.offset + last.width, o.offset + o.width) - last.offset
            last.source_ids += o.source_ids
        else:
            kept.append(o)
    return kept

def unread_door_parts(drawing, layers, walls, openings):
    """Door-layer linework that ended up in no door."""
    used = {i for o in openings for i in o.source_ids}
    by_id = {w.id: w for w in walls}
    doors = [(opening_center(by_id[o.wall_id], o), o.width) for o in openings if o.kind == "door"]
    loose = [a.id for a in drawing.arcs if a.group in layers.doors and a.id not in used
             and inside(layers.area, a.center)
             and not any(math.dist(a.center, c) <= w for c, w in doors)]
    for s in drawing.segments:
        if s.group in layers.doors:
            mid = ((s.a[0] + s.b[0]) / 2, (s.a[1] + s.b[1]) / 2)
            if inside(layers.area, mid) and not any(math.dist(mid, c) <= w + 0.1 for c, w in doors):
                loose.append(s.id)
    if not loose:
        return []
    return [Note("unread_door", "Some door-layer lines were not read as a door (sliding, very small, very wide "
                                "or unusual?).", loose)]
