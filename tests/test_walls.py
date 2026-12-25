import pytest
from floorlab3d.guess import guess_layers
from floorlab3d.model import Arc, Drawing, LayerMap, Segment
from floorlab3d.read_dxf import read_dxf
from floorlab3d.walls import find_wall_pieces

def pieces_for(make, **kw):
    d = read_dxf(make(**kw))
    return find_wall_pieces(d, guess_layers(d))

def total(pieces):
    return sum(p.length for p in pieces)

W = LayerMap(["W"], [], [])

def test_guess():
    d = Drawing(groups=["A-WALL", "A-DOOR", "A-GLAZ", "A-TEXT", "DRAWING-FRAME"])
    m = guess_layers(d)
    assert (m.walls, m.doors, m.windows) == (["A-WALL"], ["A-DOOR"], ["A-GLAZ"])

def test_thicknesses_only_match_truth(make):
    pieces, notes = pieces_for(make)
    assert {round(p.thickness, 3) for p in pieces} == {0.23, 0.115}
    assert notes == []

def test_rotated_plan_same_total_length(make):
    assert total(pieces_for(make, rotate_deg=37)[0]) == pytest.approx(total(pieces_for(make)[0]), abs=0.01)

def test_duplicate_lines_do_not_duplicate_walls(make):
    assert len(pieces_for(make, duplicate=True)[0]) == len(pieces_for(make)[0])

def test_single_line_wall_is_reported_not_invented():
    d = Drawing(segments=[Segment("s0", (0, 0), (3, 0), "W")])
    pieces, notes = find_wall_pieces(d, W)
    assert pieces == [] and notes[0].code == "unused_line" and notes[0].source_ids == ["s0"]

def test_concentric_arcs_make_curved_wall():
    d = Drawing(arcs=[Arc("a0", (0, 0), 2.0, 0, 90, "W"), Arc("a1", (0, 0), 2.2, 0, 90, "W")])
    pieces, _ = find_wall_pieces(d, W)
    assert pieces[0].thickness == pytest.approx(0.2) and len(pieces[0].path) > 8

def test_area_limits_wall_search():
    d = Drawing(segments=[Segment("s0", (0, 0), (3, 0), "W"), Segment("s1", (0, .2), (3, .2), "W")])
    assert find_wall_pieces(d, LayerMap(["W"], [], [], area=(10, 10, 20, 20)))[0] == []
