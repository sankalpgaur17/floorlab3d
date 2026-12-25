"""DXF -> Drawing."""
import itertools
import math
import tempfile
from pathlib import Path
import ezdxf
from ezdxf import path as ezpath
from .dwg import read_dwg
from .lengths import parse_length
from .model import Arc, Block, Dimension, Drawing, Label, Note, Segment

# annotation and helpers: nothing in them can be a wall or an opening
IGNORED = {"POINT", "ATTDEF", "ATTRIB", "VIEWPORT", "LEADER", "MULTILEADER", "XLINE", "RAY", "TOLERANCE"}

# $INSUNITS code -> drawing units per metre
UNITS = {1: 1 / 0.0254, 2: 1 / 0.3048, 4: 1000.0, 5: 100.0, 6: 1.0, 14: 10.0}

def bring_near_origin(d: Drawing, per_metre: float):
    """Survey coordinates are too large for the screen's arithmetic. Shift by a whole amount."""
    points = [p for s in d.segments for p in (s.a, s.b)] + [a.center for a in d.arcs]
    if not points or max(abs(v) for p in points for v in p) * per_metre <= 1e5:    # in drawing units
        return
    ox, oy = (math.floor(min(p[i] for p in points)) for i in (0, 1))
    move = lambda p: (p[0] - ox, p[1] - oy)
    for s in d.segments:
        s.a, s.b = move(s.a), move(s.b)
    for a in d.arcs:
        a.center = move(a.center)
    for b in d.blocks:
        b.insert, b.points = move(b.insert), [move(p) for p in b.points]
        b.bbox = (*move(b.bbox[:2]), *move(b.bbox[2:]))
    for l in d.labels:
        l.pos = move(l.pos)
    d.outlines = [(g, [move(p) for p in ring]) for g, ring in d.outlines]
    for x in d.dimensions:
        x.p1, x.p2, x.text_pos = move(x.p1), move(x.p2), move(x.text_pos)

def read_dxf(path, units_per_metre: float | None = None) -> Drawing:
    path = Path(path)
    converted = None
    if path.suffix.lower() == ".dwg":
        with tempfile.TemporaryDirectory(prefix="floorlab3d-dwg-") as work:
            doc, converted = read_dwg(path.resolve(), Path(work))
    else:
        try:
            doc = ezdxf.readfile(path)
        except (IOError, ezdxf.DXFError) as e:
            raise ValueError(f"This is not a readable DXF file ({e}).") from None
    upm = units_per_metre or UNITS.get(doc.header.get("$INSUNITS", 0))
    d = Drawing(units_per_metre=upm)
    if converted:
        d.notes.append(Note("dwg_converted", converted))
    if not upm:
        d.notes.append(Note("units_missing", "The file does not say what its units are. Choose them."))
    k = 1.0 / (upm or 1.0)
    ids = itertools.count()
    groups: set[str] = set()

    def pt(v):
        return (v[0] * k, v[1] * k)

    def nid(prefix):
        return f"{prefix}{next(ids)}"

    def add(e, layer_in, found, depth):
        if not e.dxf.is_supported("layer"):
            return                       # section planes and other non-drawing objects
        layer = e.dxf.layer
        if layer == "0" and layer_in:
            layer = layer_in
        kind = e.dxftype()
        if kind == "DIMENSION":
            add_dimension(e)
            return
        groups.add(layer)
        if kind == "LINE":
            a, b = pt(e.dxf.start), pt(e.dxf.end)
            d.segments.append(Segment(nid("s"), a, b, layer))
            found.extend([a, b])
        elif kind == "ARC":
            c = e.ocs().to_wcs(e.dxf.center)
            start, end = e.dxf.start_angle, e.dxf.end_angle
            if e.dxf.extrusion.z < 0:   # mirrored arc
                start, end = 180 - end, 180 - start
            arc = Arc(nid("a"), pt(c), e.dxf.radius * k, start % 360, end % 360, layer)
            d.arcs.append(arc)
            found.extend(arc.point(arc.start_deg + arc.sweep * i / 8) for i in range(9))
        elif kind in ("LWPOLYLINE", "POLYLINE", "MLINE"):
            if kind == "LWPOLYLINE" and len(e) > 2:
                ring = [pt(v) for v in ezpath.make_path(e).flattening(0.005 / k)]
                if e.closed or math.dist(ring[0], ring[-1]) < 0.01:
                    d.outlines.append((layer, ring))
            for child in e.virtual_entities():
                add(child, layer, found, depth)
        elif kind == "INSERT":
            block = doc.blocks.get(e.dxf.name)
            if block is not None and (block.block.is_xref or block.block.is_xref_overlay):
                d.missing.append(e.dxf.name)
                return
            if depth >= 8:
                d.skipped.append(("block nested too deep", layer))
                return
            if e.mcount > 1:             # an array of blocks
                for single in e.multi_insert():
                    add(single, layer_in, found, depth + 1)
                return
            inner: list = []
            for child in e.virtual_entities():
                add(child, layer, inner, depth + 1)
            if inner:
                xs, ys = zip(*inner)
                d.blocks.append(Block(nid("b"), e.dxf.name, pt(e.dxf.insert), e.dxf.rotation,
                                      (min(xs), min(ys), max(xs), max(ys)), layer, inner))
                found.extend(inner)
        elif kind in ("TEXT", "MTEXT"):
            text = (e.plain_text() if hasattr(e, "plain_text") else e.dxf.text).strip()
            if text:
                d.labels.append(Label(nid("t"), text, pt(e.dxf.insert), layer))
        elif kind in ("CIRCLE", "ELLIPSE", "SPLINE"):
            pts = [pt(v) for v in ezpath.make_path(e).flattening(0.002 / k)]
            for a, b in zip(pts, pts[1:]):
                d.segments.append(Segment(nid("s"), a, b, layer))
            found.extend(pts)
        elif kind not in IGNORED:
            d.skipped.append((kind, layer))

    def add_dimension(e):
        if e.dimtype not in (0, 1):   # linear and aligned only
            return
        a, b = e.dxf.defpoint2, e.dxf.defpoint3
        if e.dimtype == 0:            # measured along the dimension's angle
            ang = math.radians(e.dxf.get("angle", 0))
            ux, uy = math.cos(ang), math.sin(ang)
            run = (b[0] - a[0]) * ux + (b[1] - a[1]) * uy
            b = (a[0] + run * ux, a[1] + run * uy)
        raw = e.dxf.get("text", "")
        if raw in ("", "<>"):
            value = math.dist(pt(a), pt(b))
            raw = f"{math.dist((a[0], a[1]), (b[0], b[1])):.0f}"
        else:
            unit = {1000.0: "mm", 100.0: "cm", 1.0: "m"}.get(upm, "mm")
            value = parse_length(raw.replace("<>", ""), unit)
        d.dimensions.append(Dimension(nid("d"), value, raw, pt(a), pt(b),
                                      pt(e.dxf.get("text_midpoint", a)), "dxf"))

    unreadable = []
    for e in doc.modelspace():
        try:
            add(e, None, [], 0)
        except Exception:          # one damaged object must not stop the rest, or pass unnoticed
            unreadable.append(e.dxftype())
    if unreadable:
        d.notes.append(Note("unreadable_objects", f"{len(unreadable)} object(s) in the file could not be read "
                                                  f"({', '.join(sorted(set(unreadable)))}). Check for gaps."))
    d.groups = sorted(groups)
    d.hidden = [l.dxf.name for l in doc.layers if l.is_off() or l.is_frozen()]
    bring_near_origin(d, upm or 1.0)
    return d
