import ezdxf
import pytest
from floorlab3d.build import build
from floorlab3d.geometry3d import wall_boxes
from floorlab3d.guess import guess_layers
from floorlab3d.model import Drawing, Heights, LayerMap, Segment
from floorlab3d.read_dxf import read_dxf
from floorlab3d.report import face_offset

def outlined(make, tmp_path, tags=True):
    doc = ezdxf.readfile(make())
    m = doc.modelspace()
    for name in ("AREA-ASSIGN", "Rooms-Information"):
        doc.layers.add(name)
    for x0, y0, x1, y1 in [(230, 230, 4943, 3943), (5058, 230, 8770, 3943)]:
        m.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": "AREA-ASSIGN"})
    if tags:
        m.add_mtext("Bldg.1, Room 126A\\P128006-Services\\PFICM: Mechanical\\PASF: ",
                    dxfattribs={"layer": "Rooms-Information", "char_height": 100}).set_location((1000, 3000))
    doc.saveas(tmp_path / "o.dxf")
    return read_dxf(tmp_path / "o.dxf")

def test_room_outlines_are_used_as_drawn(make, tmp_path):
    d = outlined(make, tmp_path)
    layers = guess_layers(d)
    assert layers.rooms == ["AREA-ASSIGN"]
    b = build(d, layers)
    assert [round(r.area_m2, 2) for r in b.rooms] == [17.5, 13.78]
    assert (b.rooms[0].name, b.rooms[0].use) == ("126A", "Mechanical")
    assert b.rooms[1].name == "Kitchen"
    assert not any(n.code in ("unclosed_room", "no_rooms") for n in b.notes)

def test_without_an_outline_layer_rooms_come_from_the_walls(make):
    d = read_dxf(make())
    layers = guess_layers(d)
    assert layers.rooms == [] and len(build(d, layers).rooms) == 4

def glazed_run():
    """A wall face pair, then a long glass partition: two outer lines and panes down the middle."""
    seg = lambda i, a, b, g: Segment(f"{g}{i}", a, b, g)
    wall = [seg(0, (0, 0), (0, 4), "W"), seg(1, (.2, 0), (.2, 4), "W")]
    glass = [seg(0, (.2, 2), (6, 2), "G"), seg(1, (.2, 2.18), (6, 2.18), "G")]
    glass += [seg(2 + i, (.25 + i * 1.15, 2.08), (1.35 + i * 1.15, 2.08), "G") for i in range(5)]
    return Drawing(segments=wall + glass, units_per_metre=1)

def test_long_glazing_with_no_wall_becomes_a_glass_wall():
    b = build(glazed_run(), LayerMap(["W"], [], ["G"]))
    glass = [w for w in b.walls if w.glazed]
    assert len(glass) == 1 and glass[0].thickness == pytest.approx(0.18) and glass[0].length > 5.7
    assert not any(n.code == "unattached_opening" for n in b.notes)
    boxes = [x for x in wall_boxes(b, Heights()) if x["wall_id"] == glass[0].id]
    assert {(x["kind"], x["z0"], x["z1"]) for x in boxes} == {("glass", 0, 2.7)}

def test_ordinary_windows_stay_windows(make):
    d = read_dxf(make())
    b = build(d, guess_layers(d))
    assert sum(o.kind == "window" for o in b.openings) == 4 and not any(w.glazed for w in b.walls)

def test_separate_glass_runs_at_nearly_the_same_offset_are_all_found():
    """Two partitions a few centimetres out of line with each other, far apart along the wall."""
    seg = lambda i, a, b: Segment(f"G{i}", a, b, "G")
    wall = [Segment("W0", (0, 0), (0, 4), "W"), Segment("W1", (.2, 0), (.2, 4), "W")]
    glass = [seg(0, (1, 2.00), (4, 2.00)), seg(1, (1, 2.18), (4, 2.18)),
             seg(2, (6, 2.05), (9, 2.05)), seg(3, (6, 2.23), (9, 2.23))]
    b = build(Drawing(segments=wall + glass, units_per_metre=1), LayerMap(["W"], [], ["G"]))
    assert sorted((round(w.length, 1), round(w.thickness, 2)) for w in b.walls if w.glazed) == [(3.0, .18), (3.0, .18)]

def test_panes_inside_a_glass_wall_do_not_count_as_wall_offset():
    d = glazed_run()
    b = build(d, LayerMap(["W"], [], ["G"]))
    assert face_offset(d, b) <= 0.001
