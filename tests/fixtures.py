"""Drawings with known truth. Plan in metres; DXF written in millimetres."""
import math
import ezdxf
from shapely.geometry import box, LineString
from shapely.ops import unary_union

T, t = 0.23, 0.115
WALL_RECTS = [(0,0,9,T), (0,7-T,9,7), (0,T,T,7-T), (9-T,T,9,7-T),
              (T,4-t/2,9-T,4+t/2), (5-t/2,T,5+t/2,4-t/2), (4.5-t/2,4+t/2,4.5+t/2,7-T)]
OPENINGS = [(0,'x',1.2,3.0,'window'), (0,'x',6.2,7.7,'window'), (1,'x',1.5,3.0,'window'),
            (1,'x',6.0,7.5,'window'), (2,'y',1.4,2.4,'door'), (4,'x',3.2,4.1,'door'),
            (4,'x',5.4,6.3,'door'), (5,'y',2.3,3.5,'door')]
ROOMS = {"Living": 17.50, "Kitchen": 13.78, "Bedroom 1": 11.43, "Bedroom 2": 11.43}
ROOM_POS = {"Living": (2.6, 2.0), "Kitchen": (7.0, 2.0), "Bedroom 1": (2.4, 5.4), "Bedroom 2": (6.6, 5.4)}
# (p1, p2, offset of the dimension line from p1-p2)
DIMS = [((0,7),(9,7),1.1), ((0,7),(5,7),0.5), ((5,7),(9,7),0.5),
        ((0,0),(4.5,0),-0.6), ((4.5,0),(9,0),-0.6),
        ((0,0),(0,4),0.6), ((0,4),(0,7),0.6), ((0,0),(0,7),1.2)]

def opening_rect(o):
    i, axis, a, b, _ = o
    x0, y0, x1, y1 = WALL_RECTS[i]
    return (a, y0, b, y1) if axis == 'x' else (x0, a, x1, b)

def opening_truth(o):
    """(centre point, width, kind)"""
    x0, y0, x1, y1 = opening_rect(o)
    return ((x0+x1)/2, (y0+y1)/2), o[3]-o[2], o[4]

def wall_outline_segments():
    solid = unary_union([box(*r) for r in WALL_RECTS]).difference(
        unary_union([box(*opening_rect(o)) for o in OPENINGS]))
    polys = getattr(solid, "geoms", [solid])
    rings = []
    for p in polys:
        for ring in [p.exterior, *p.interiors]:
            rings.append(list(ring.simplify(1e-6).coords))
    return rings

def write_dxf(path, *, rotate_deg=0, polylines=False, in_block=False, duplicate=False,
              insunits=4, drop_layer=None):
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = insunits
    for name in ["A-WALL", "A-DOOR", "A-GLAZ", "A-TEXT", "A-DIMS"]:
        doc.layers.add(name)
    msp = doc.modelspace()
    ang = math.radians(rotate_deg)
    def P(x, y):
        return ((x*math.cos(ang)-y*math.sin(ang))*1000, (x*math.sin(ang)+y*math.cos(ang))*1000)
    walls = doc.blocks.new("WALLS") if in_block else msp
    for ring in wall_outline_segments():
        if drop_layer == "A-WALL": break
        if polylines:
            walls.add_lwpolyline([P(*c) for c in ring[:-1]], close=True, dxfattribs={"layer": "A-WALL"})
        else:
            for a, b in zip(ring, ring[1:]):
                walls.add_line(P(*a), P(*b), dxfattribs={"layer": "A-WALL"})
                if duplicate:
                    walls.add_line(P(*b), P(*a), dxfattribs={"layer": "A-WALL"})
    if in_block:
        msp.add_blockref("WALLS", (0, 0), dxfattribs={"layer": "0"})
    door_blk = doc.blocks.new("DOOR")   # unit door: hinge at origin, opening along +x
    door_blk.add_arc((0, 0), 1000, 0, 90, dxfattribs={"layer": "A-DOOR"})
    door_blk.add_line((0, 0), (0, 1000), dxfattribs={"layer": "A-DOOR"})
    win_blk = doc.blocks.new("WIN")     # unit window: 1000 long, 100 deep, centred on y
    for y in (-50, 0, 50):
        win_blk.add_line((0, y), (1000, y), dxfattribs={"layer": "A-GLAZ"})
    first_door = True
    for i, axis, a, b, kind in OPENINGS:
        x0, y0, x1, y1 = WALL_RECTS[i]
        w = b - a
        base = 0 if axis == 'x' else 90
        start = (a, (y0+y1)/2) if axis == 'x' else ((x0+x1)/2, a)
        layer = "A-DOOR" if kind == "door" else "A-GLAZ"
        if layer == drop_layer: continue
        if kind == "window":
            depth = (y1-y0) if axis == 'x' else (x1-x0)
            msp.add_blockref("WIN", P(*start), dxfattribs={"layer": layer, "rotation": base+rotate_deg,
                             "xscale": w, "yscale": depth*1000/100})
        elif first_door:
            first_door = False
            msp.add_blockref("DOOR", P(*start), dxfattribs={"layer": layer, "rotation": base+rotate_deg,
                             "xscale": w, "yscale": w})
        else:
            msp.add_arc(P(*start), w*1000, base+rotate_deg, base+90+rotate_deg, dxfattribs={"layer": layer})
            n = math.radians(base+90+rotate_deg)
            s = P(*start)
            msp.add_line(s, (s[0]+w*1000*math.cos(n), s[1]+w*1000*math.sin(n)), dxfattribs={"layer": layer})
    for name, pos in ROOM_POS.items():
        msp.add_text(name, dxfattribs={"layer": "A-TEXT", "height": 200}).set_placement(P(*pos))
    for p1, p2, off in DIMS:
        dim = msp.add_aligned_dim(p1=P(*p1), p2=P(*p2), distance=off*1000,
                                  dxfattribs={"layer": "A-DIMS"}, override={"dimdec": 0, "dimtxt": 200, "dimlfac": 1})
        dim.render()
    doc.saveas(path)

PT_PER_M_AT_1 = 72 / 25.4 * 1000       # points per metre on paper at 1:1
ORIGIN = (170, 170)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

def _outline_text(c, text, x, y, size, angle):
    """Digits drawn as filled shapes, the way many CAD plots write them."""
    from fontTools.ttLib import TTFont
    from fontTools.pens.basePen import BasePen
    font = TTFont(FONT)
    glyphs, cmap = font.getGlyphSet(), font.getBestCmap()
    scale = size / font["head"].unitsPerEm
    width = sum(glyphs[cmap[ord(ch)]].width for ch in text) * scale

    class Pen(BasePen):
        def __init__(self, path, dx):
            super().__init__(glyphs); self.path, self.dx = path, dx
        def p(self, pt): return (self.dx + pt[0] * scale, pt[1] * scale)
        def _moveTo(self, a): self.path.moveTo(*self.p(a))
        def _lineTo(self, a): self.path.lineTo(*self.p(a))
        def _curveToOne(self, a, b, d): self.path.curveTo(*self.p(a), *self.p(b), *self.p(d))
        def _closePath(self): self.path.close()

    c.saveState(); c.translate(x, y); c.rotate(angle)
    path, dx = c.beginPath(), -width / 2
    for ch in text:
        g = glyphs[cmap[ord(ch)]]
        g.draw(Pen(path, dx)); dx += g.width * scale
    c.drawPath(path, stroke=0, fill=1)
    c.restoreState()

def write_pdf(path, *, scale=50, text_as_paths=False, unit="mm", scanned=False,
              labels=None, no_dimensions=False, pages=1):
    """labels: {index into DIMS: text} to print something else than the truth."""
    from reportlab.pdfgen import canvas
    from reportlab.lib.utils import ImageReader
    from PIL import Image, ImageDraw
    c = canvas.Canvas(str(path), pagesize=(1190, 842))
    k = PT_PER_M_AT_1 / scale
    P = lambda x, y: (ORIGIN[0] + x * k, ORIGIN[1] + y * k)
    if scanned:
        image = Image.new("L", (1190, 842), 255)
        ImageDraw.Draw(image).rectangle((100, 100, 900, 700), outline=0, width=4)
        c.drawImage(ImageReader(image), 0, 0, 1190, 842)
        c.save(); return
    c.setLineWidth(0.7)
    for ring in wall_outline_segments():
        for a, b in zip(ring, ring[1:]):
            c.line(*P(*a), *P(*b))
    for i, axis, a, b, kind in OPENINGS:
        x0, y0, x1, y1 = WALL_RECTS[i]
        w = b - a
        if kind == "window":
            c.setStrokeColorRGB(0, 0.5, 0.8); c.setLineWidth(0.35)
            for f in (0, 0.5, 1):
                if axis == 'x': c.line(*P(a, y0 + (y1-y0)*f), *P(b, y0 + (y1-y0)*f))
                else: c.line(*P(x0 + (x1-x0)*f, a), *P(x0 + (x1-x0)*f, b))
        else:
            c.setStrokeColorRGB(0.8, 0.4, 0); c.setLineWidth(0.3)
            base = 0 if axis == 'x' else 90
            hx, hy = (a, (y0+y1)/2) if axis == 'x' else ((x0+x1)/2, a)
            cx, cy = P(hx, hy)
            c.arc(cx - w*k, cy - w*k, cx + w*k, cy + w*k, base, 90)
            end = (hx, hy + w) if axis == 'x' else (hx - w, hy)
            c.line(cx, cy, *P(*end))
    c.setStrokeColorRGB(0, 0, 0)
    for name, pos in ROOM_POS.items():
        c.setFont("Helvetica", 11); c.drawCentredString(*P(*pos), name)
    if not no_dimensions:
        per = {"mm": 1000, "cm": 100, "m": 1}[unit]
        for n, (p1, p2, off) in enumerate(DIMS):
            horizontal = p1[1] == p2[1]
            shift = (0, off) if horizontal else (-off, 0)
            a = P(p1[0] + shift[0], p1[1] + shift[1]); b = P(p2[0] + shift[0], p2[1] + shift[1])
            c.setStrokeColorRGB(0.4, 0.4, 0.4); c.setLineWidth(0.15)
            c.line(*a, *b)
            for q in (a, b):
                c.line(q[0] - 4, q[1] - 4, q[0] + 4, q[1] + 4)
            length = abs(p2[0] - p1[0]) + abs(p2[1] - p1[1])
            text = (labels or {}).get(n, f"{length * per:g}")
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            x, y, angle = (mx, my + 3, 0) if horizontal else (mx - 3, my, 90)
            if text_as_paths:
                _outline_text(c, text, x, y, 10, angle)
            else:
                c.saveState(); c.translate(x, y); c.rotate(angle)
                c.setFont("Helvetica", 10); c.drawCentredString(0, 0, text); c.restoreState()
    for _ in range(pages - 1):
        c.showPage(); c.line(0, 0, 10, 10)
    c.save()
