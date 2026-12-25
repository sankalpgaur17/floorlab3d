from floorlab3d.geometry3d import wall_boxes
from floorlab3d.model import Building, Heights, Opening, Wall

def zs_at(kind, x):
    wall = Wall("w0", [(0, 0), (4, 0)], 0.2)
    ops = [Opening("o0", kind, "w0", 1.0, 1.0)]
    boxes = wall_boxes(Building([wall], ops, [], []), Heights())
    hit = [b for b in boxes if min(p[0] for p in b["footprint"]) < x < max(p[0] for p in b["footprint"])]
    return sorted((b["z0"], b["z1"], b["kind"]) for b in hit)

def test_door_leaves_lintel_only():
    assert zs_at("door", 1.5) == [(2.1, 2.7, "wall")]

def test_window_has_sill_glass_and_head():
    assert zs_at("window", 1.5) == [(0, 0.9, "wall"), (0.9, 2.1, "glass"), (2.1, 2.7, "wall")]

def test_solid_part_is_full_height():
    assert zs_at("door", 0.5) == [(0, 2.7, "wall")]

def test_footprint_has_the_wall_thickness():
    box = wall_boxes(Building([Wall("w0", [(0, 0), (4, 0)], 0.2)], [], [], []), Heights())[0]
    assert sorted({round(p[1], 3) for p in box["footprint"]}) == [-0.1, 0.1]

def test_outer_corner_is_filled():
    walls = [Wall("w0", [(0, 0), (4, 0)], 0.2), Wall("w1", [(0, 0), (0, 3)], 0.2)]
    boxes = wall_boxes(Building(walls, [], [], []), Heights())
    from shapely.geometry import Point, Polygon
    assert any(Polygon(b["footprint"]).contains(Point(-0.08, -0.08)) for b in boxes)
