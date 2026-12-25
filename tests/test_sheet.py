"""One sheet holding several drawings: find the floor plans, and stack them."""
import ezdxf
import pytest
from fastapi.testclient import TestClient
from floorlab3d.guess import guess_layers
from floorlab3d.read_dxf import read_dxf
from floorlab3d.server import app
from floorlab3d.sheet import align, find_floors

def plan(m, x, y, w=9000, d=7000):
    """Outer walls 230 thick and one inner wall, drawn as face lines in millimetres."""
    ring = lambda a, b, c, e: [((a, b), (c, b)), ((c, b), (c, e)), ((c, e), (a, e)), ((a, e), (a, b))]
    lines = ring(x, y, x + w, y + d) + ring(x + 230, y + 230, x + w - 230, y + d - 230)
    lines += [((x + 4000, y + 230), (x + 4000, y + d - 230)), ((x + 4115, y + 230), (x + 4115, y + d - 230))]
    for a, b in lines:
        m.add_line(a, b, dxfattribs={"layer": "A-WALL"})

def title(m, text, x, y):
    m.add_mtext(text, dxfattribs={"char_height": 250, "layer": "TEXT"}).set_location((x, y))

def sheet(tmp_path, titles, name="sheet.dxf"):
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 4
    doc.layers.add("A-WALL")
    doc.layers.add("TEXT")
    m = doc.modelspace()
    for text, x, y in titles:
        plan(m, x, y)
        title(m, text, x + 3000, y - 600)
    frame = [(-3000, -3000), (40000, -3000), (40000, 30000), (-3000, 30000)]
    for a, b in zip(frame, frame[1:] + frame[:1]):
        m.add_line(a, b, dxfattribs={"layer": "A-WALL"})
    doc.saveas(tmp_path / name)
    return tmp_path / name

HOUSE = [("FIRST FLOOR PLAN", 12000, 0), ("GROUND FLOOR PLAN", 0, 0), ("TERRACE PLAN", 24000, 0), ("FRONT ELEVATION", 0, 15000)]

def floors_of(path):
    d = read_dxf(path)
    return find_floors(d, guess_layers(d))

def test_floor_plans_are_found_by_their_titles_in_storey_order(tmp_path):
    floors = floors_of(sheet(tmp_path, HOUSE))
    assert [(f["name"], f["level"]) for f in floors] == [("GROUND FLOOR PLAN", 0), ("FIRST FLOOR PLAN", 1), ("TERRACE PLAN", 2)]
    widths = [f["area"][2] - f["area"][0] for f in floors]
    assert all(8.9 < w < 10 for w in widths), widths

def test_a_plain_plan_is_not_split(tmp_path):
    assert floors_of(sheet(tmp_path, [("Living room", 0, 0)])) == []

def test_a_site_plan_does_not_replace_the_real_floor(tmp_path):
    path = sheet(tmp_path, [("STILT FLOOR PLAN", 0, 0), ("FIRST FLOOR PLAN", 12000, 0)])
    doc = ezdxf.readfile(path)
    m = doc.modelspace()
    plan(m, 24000, 0, 4500, 3500)
    title(m, "STILT PLAN", 25000, -600)
    doc.saveas(path)
    floors = floors_of(path)
    assert [f["name"] for f in floors] == ["STILT FLOOR PLAN", "FIRST FLOOR PLAN"]

def test_floors_are_lined_up_by_their_walls():
    a = [(0, 0), (9, 0), (9, 7), (0, 7), (4, 0), (4, 7)]
    b = [(x + 12.5, y - 3.2) for x, y in a[:4]] + [(30, 30)]
    assert align(a, b) == pytest.approx((-12.5, 3.2), abs=0.05)

def test_house_endpoint_stacks_the_floors(tmp_path):
    client = TestClient(app)
    with open(sheet(tmp_path, HOUSE), "rb") as f:
        job = client.post("/api/jobs", files={"file": ("sheet.dxf", f)}).json()
    assert len(job["floors"]) == 3
    floors = [{"job_id": job["job_id"], "name": f["name"], "level": f["level"],
               "layers": {**job["guess"], "area": f["area"]}} for f in job["floors"]]
    got = client.post("/api/house", json={"floors": floors}).json()["floors"]
    assert [f["name"] for f in got] == ["GROUND FLOOR PLAN", "FIRST FLOOR PLAN", "TERRACE PLAN"]
    spans = []
    for f in got:
        assert len(f["building"]["walls"]) == 5 and len(f["building"]["rooms"]) == 2 and f["outline"]
        xs = [x + f["offset"][0] for w in f["building"]["walls"] for x, _ in w["path"]]
        spans.append((min(xs), max(xs)))
    assert spans[1] == pytest.approx(spans[0], abs=0.05) and spans[2] == pytest.approx(spans[0], abs=0.05)
    assert max(b["z1"] for b in got[2]["boxes"]) <= 1.1      # a terrace has a parapet, not full walls

def test_a_hollow_table_around_the_drawings_does_not_swallow_them(tmp_path):
    path = sheet(tmp_path, [("GROUND FLOOR PLAN", 0, 0), ("FIRST FLOOR PLAN", 12000, 0)])
    doc = ezdxf.readfile(path)
    m = doc.modelspace()
    ring = [(-2000, -2000), (10000, -2000), (22000, -2000), (22000, 9000), (10000, 9000), (-2000, 9000), (-2000, -2000)]
    for a, b in zip(ring, ring[1:]):
        m.add_line(a, b, dxfattribs={"layer": "A-WALL"})
    doc.saveas(path)
    assert [round(f["area"][2] - f["area"][0]) for f in floors_of(path)] == [9, 9]

def test_drawings_whose_boxes_only_touch_at_a_corner_stay_apart(tmp_path):
    path = sheet(tmp_path, [("GROUND FLOOR PLAN", 0, 0), ("FIRST FLOOR PLAN", 12000, 0)])
    doc = ezdxf.readfile(path)
    m = doc.modelspace()
    # an L of lines whose box clips a corner of both plans without coming near their walls
    for a, b in [((8000, 8500), (8000, 15000)), ((8000, 15000), (13000, 15000)), ((13000, 8500), (13000, 15000))]:
        m.add_line(a, b, dxfattribs={"layer": "A-WALL"})
    doc.saveas(path)
    assert [round(f["area"][2] - f["area"][0]) for f in floors_of(path)] == [9, 9]
