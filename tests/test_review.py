"""Messy input found by the final review. Nothing may vanish or appear without a word."""
import math
import time
import ezdxf
import pytest
from fastapi.testclient import TestClient
from floorlab3d.build import build
from floorlab3d.dims import dimension_spans
from floorlab3d.guess import guess_layers, guess_styles
from floorlab3d.model import Arc, Drawing, Heights, LayerMap, Segment
from floorlab3d.openings import attach_openings
from floorlab3d.read_dxf import read_dxf
from floorlab3d.read_pdf import read_pdf
from floorlab3d.report import make_report
from floorlab3d.server import app
from floorlab3d.walls import find_wall_pieces

L = LayerMap(["W"], ["D"], ["G"])

def lines(*pairs, group="W", start=0):
    return [Segment(f"{group}{start + i}", a, b, group) for i, (a, b) in enumerate(pairs)]

def horizontal(*ys, x0=0, x1=4):
    return [((x0, y), (x1, y)) for y in ys]

def built(d, layers=L):
    d.units_per_metre = d.units_per_metre or 1
    return build(d, layers)

def dxf(tmp_path, fill, layers=("A-WALL", "A-DOOR", "A-GLAZ")):
    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = 6
    for name in layers:
        doc.layers.add(name)
    fill(doc, doc.modelspace())
    doc.saveas(tmp_path / "t.dxf")
    return read_dxf(tmp_path / "t.dxf")

W = {"layer": "A-WALL"}

def room_lines(m, w=5, h=4, t=0.2):
    for x0, y0, x1, y1 in [(0, 0, w, h), (t, t, w - t, h - t)]:
        m.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs=W)

# C1
def test_mline_walls_are_read(tmp_path):
    d = dxf(tmp_path, lambda doc, m: m.add_mline([(0, 0), (4, 0)], dxfattribs={**W, "scale_factor": 0.2}))
    assert len(find_wall_pieces(d, LayerMap(["A-WALL"], [], []))[0]) == 1

def test_block_arrays_are_expanded(tmp_path):
    def fill(doc, m):
        b = doc.blocks.new("P")
        b.add_line((0, 0), (0, 3), dxfattribs=W); b.add_line((0.2, 0), (0.2, 3), dxfattribs=W)
        m.add_blockref("P", (0, 0), dxfattribs=W).dxf.update({"column_count": 3, "column_spacing": 2})
    d = dxf(tmp_path, fill)
    assert len(find_wall_pieces(d, LayerMap(["A-WALL"], [], []))[0]) == 3

def test_unread_object_types_on_wall_layers_are_listed(tmp_path):
    def fill(doc, m):
        room_lines(m)
        m.add_solid([(1, 1), (1.2, 1), (1, 3), (1.2, 3)], dxfattribs=W)
    d = dxf(tmp_path, fill)
    notes = build(d, guess_layers(d)).notes
    assert any(n.code == "skipped_objects" and "SOLID" in n.message for n in notes)

def test_missing_xref_is_listed(tmp_path):
    def fill(doc, m):
        room_lines(m)
        doc.add_xref_def("other.dxf", "XR")
        m.add_blockref("XR", (0, 0))
    d = dxf(tmp_path, fill)
    assert any(n.code == "missing_reference" for n in build(d, guess_layers(d)).notes)

# C2
def test_filled_pdf_walls_are_read(tmp_path):
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(tmp_path / "f.pdf"), pagesize=(600, 600))
    c.rect(100, 100, 300, 8, stroke=0, fill=1)
    c.save()
    d = read_pdf(tmp_path / "f.pdf")
    assert len(d.segments) == 4 and guess_styles(d).walls == d.groups

# C3
def test_nearly_parallel_walls_keep_their_own_angle():
    rise = 30 * math.tan(math.radians(0.45))
    d = Drawing(segments=lines(*horizontal(0, .2, 3, 3.2, x1=30), ((0, 6), (30, 6 + rise)), ((0, 6.2), (30, 6.2 + rise))))
    pieces, _ = find_wall_pieces(d, L)
    ys = sorted((round(p.path[0][1], 3), round(p.path[-1][1], 3)) for p in pieces)
    assert ys == [(0.1, 0.1), (3.1, 3.1), (6.1, round(6.1 + rise, 3))]

def test_offset_counts_wall_ends():
    d = Drawing(segments=lines(*horizontal(0, .2)), units_per_metre=1)
    b = built(d)
    b.walls[0].path = [(0, .1), (4, .15)]
    assert make_report(d, b, Heights())["max_face_offset_m"] > 0.04

# C4, I8
def test_cavity_wall_is_one_wall_not_an_invented_one():
    pieces, notes = find_wall_pieces(Drawing(segments=lines(*horizontal(0, .10, .15, .25))), L)
    assert [round(p.thickness, 3) for p in pieces] == [0.25]
    assert any(n.code == "cavity_wall" for n in notes)

def test_stair_treads_are_not_walls():
    pieces, notes = find_wall_pieces(Drawing(segments=lines(*horizontal(0, .28, .56, .84, 1.12))), L)
    assert pieces == [] and any(n.code == "repeating_lines" for n in notes)

def test_hidden_layers_are_not_preselected(tmp_path):
    def fill(doc, m):
        doc.layers.get("A-WALL-DEMO").freeze()
        room_lines(m)
    d = dxf(tmp_path, fill, layers=("A-WALL", "A-WALL-DEMO"))
    d.groups = sorted({*d.groups, "A-WALL-DEMO"})
    assert guess_layers(d).walls == ["A-WALL"]

def test_dashed_pdf_lines_are_a_separate_style(tmp_path):
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(tmp_path / "d.pdf"), pagesize=(600, 600))
    c.line(100, 100, 400, 100); c.setDash(4, 2); c.line(100, 200, 400, 200)
    c.save()
    assert len(read_pdf(tmp_path / "d.pdf").groups) == 2

# C5
def test_far_coordinates_are_brought_to_the_origin(tmp_path):
    def fill(doc, m):
        m.add_line((500000, 4500000), (500004, 4500000), dxfattribs=W)
    d = dxf(tmp_path, fill)
    assert max(abs(v) for v in (*d.segments[0].a, *d.segments[0].b)) < 100

# C6, I12
def test_impossible_door_size_points_to_units():
    d = Drawing(segments=lines(*horizontal(0, .2)), arcs=[Arc("a", (1, .1), .09, 0, 90, "D")])
    assert any(n.code == "size_implausible" and "door" in n.message.lower() for n in built(d).notes)

def test_no_closed_room_is_said():
    assert any(n.code == "no_rooms" for n in built(Drawing(segments=lines(*horizontal(0, .2)))).notes)

@pytest.mark.parametrize("kw,code", [({"scale": 5}, "paper_scale"), ({"only": 1}, "single_dimension")])
def test_pdf_scale_is_questioned(pdf, kw, code):
    client = TestClient(app)
    path = pdf(scale=50)
    with open(path, "rb") as f:
        job = client.post("/api/jobs", files={"file": ("p.pdf", f)}).json()
    if "only" in kw:
        from floorlab3d import server
        dims_job = server.jobs[job["job_id"]]
        real = server.load
        server.load = lambda j, u=None: _keep(real(j, u), 1)
        try:
            out = client.post(f"/api/jobs/{job['job_id']}/build", json={"layers": job["guess"]}).json()
        finally:
            server.load = real
    else:
        k = 72 / 25.4 * 1000 / 5
        client.post(f"/api/jobs/{job['job_id']}/calibrate", json={"p1": [0, 0], "p2": [k, 0], "length_m": 1})
        out = client.post(f"/api/jobs/{job['job_id']}/build", json={"layers": job["guess"]}).json()
    assert any(n["code"] == code for n in out["building"]["notes"])

def _keep(drawing, n):
    drawing.dimensions = drawing.dimensions[:n]
    return drawing

# I1, I2, I3
def test_two_line_windows_close_together_stay_two():
    wall = lines(*[s for x0, x1 in [(0, 1), (2, 2.15), (3.15, 5)] for s in horizontal(0, .2, x0=x0, x1=x1)])
    glass = lines(*horizontal(.05, .15, x0=1, x1=2), *horizontal(.05, .15, x0=2.15, x1=3.15), group="G")
    d = Drawing(segments=wall + glass)
    ops = attach_openings(find_wall_pieces(d, L)[0], d, L)[1]
    assert [round(o.width, 2) for o in ops] == [1.0, 1.0]

@pytest.mark.parametrize("radius,sweep", [(.45, 90), (1.8, 90), (.9, 180)])
def test_unusual_door_symbol_is_listed(radius, sweep):
    d = Drawing(segments=lines(*horizontal(0, .2)), arcs=[Arc("a", (1, .1), radius, 0, sweep, "D")])
    _, ops, notes = attach_openings(find_wall_pieces(d, L)[0], d, L)
    assert ops or any("a" in n.source_ids for n in notes)

def test_sliding_door_lines_are_listed():
    d = Drawing(segments=lines(*horizontal(0, .2)) + lines(((1, .08), (1.9, .08)), group="D"))
    _, ops, notes = attach_openings(find_wall_pieces(d, L)[0], d, L)
    assert ops == [] and any(n.code == "unread_door" for n in notes)

def test_door_drawn_twice_is_one_door():
    d = Drawing(segments=lines(*horizontal(0, .2)),
                arcs=[Arc("a", (1, .1), .9, 0, 90, "D"), Arc("b", (1, .1), .9, 0, 90, "D")])
    assert len(attach_openings(find_wall_pieces(d, L)[0], d, L)[1]) == 1

def test_duplicate_curves_make_one_wall():
    d = Drawing(arcs=[Arc(i, (0, 0), r, 0, 90, "W") for i, r in [("a", 2), ("b", 2), ("c", 2.2), ("d", 2.2)]])
    assert len(find_wall_pieces(d, L)[0]) == 1

# I4, I5, I7
def test_column_is_listed():
    s = lines(((0, 0), (.3, 0)), ((.3, 0), (.3, .3)), ((.3, .3), (0, .3)), ((0, .3), (0, 0)))
    pieces, notes = find_wall_pieces(Drawing(segments=s), L)
    assert pieces or notes

def test_curved_wall_cut_short_is_listed():
    d = Drawing(arcs=[Arc("a", (0, 0), 2, 0, 80, "W"), Arc("b", (0, 0), 2.2, 0, 180, "W")])
    assert any(n.code == "unused_line" for n in find_wall_pieces(d, L)[1])

def test_wall_crossing_the_area_is_kept():
    d = Drawing(segments=lines(*horizontal(0, .2, x1=12)))
    assert find_wall_pieces(d, LayerMap(["W"], [], [], area=(-1, -1, 5, 1)))[0]

# I6
def test_area_chosen_before_units_still_applies(make):
    client = TestClient(app)
    with open(make(insunits=0), "rb") as f:
        job = client.post("/api/jobs", files={"file": ("p.dxf", f)}).json()
    assert job["display_upm"] == 1
    out = client.post(f"/api/jobs/{job['job_id']}/build", json={"layers": {**job["guess"], "area": [-500, -500, 9500, 7500]},
                      "units_per_metre": 1000, "area_upm": 1}).json()
    assert len(out["building"]["walls"]) == 7 and out["display_upm"] == 1000

# I9
def test_blocks_can_be_highlighted(make):
    client = TestClient(app)
    with open(make(), "rb") as f:
        job = client.post("/api/jobs", files={"file": ("p.dxf", f)}).json()
    assert any(l["id"].startswith("b") for l in job["lines"])

# I10
def test_many_lines_stay_quick():
    faces = [s for i in range(1600) for s in horizontal(i, i + .2, x0=0, x1=3)]
    strokes = [((i * .05, -5), (i * .05 + .1, -4.9)) for i in range(12000)]
    d = Drawing(segments=lines(*faces, *strokes))
    start = time.time()
    built(d)
    dimension_spans(d)
    assert time.time() - start < 30

# I11
@pytest.mark.parametrize("turn", [90, 180, 270])
def test_rotated_pdf_pages_read_the_same(pdf, tmp_path, turn):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(pdf())
    doc[0].set_rotation(turn)
    doc.save(tmp_path / "r.pdf")
    from floorlab3d.dims import find_dimensions
    d = read_pdf(tmp_path / "r.pdf")
    assert sorted(x.raw for x in find_dimensions(d)) == ["3000", "4000", "4000", "4500", "4500", "5000", "7000", "9000"]
    assert "Bedroom 1" in [l.text for l in d.labels]

def test_outlined_numbers_with_shifted_page_box(pdf, tmp_path):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(pdf(text_as_paths=True))
    doc[0].set_cropbox(40, 40, 1150, 800)
    doc[0].set_mediabox(40, 40, 1150, 800)
    doc.save(tmp_path / "c.pdf")
    from floorlab3d.dims import ocr_missing
    d = read_pdf(tmp_path / "c.pdf")
    assert len(ocr_missing(tmp_path / "c.pdf", 0, d, [], "mm")) == 8
