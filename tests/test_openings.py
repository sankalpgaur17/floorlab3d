import math
import pytest
from fixtures import OPENINGS, opening_truth
from floorlab3d.guess import guess_layers
from floorlab3d.model import Arc, Drawing, LayerMap, Segment, opening_center
from floorlab3d.openings import attach_openings
from floorlab3d.read_dxf import read_dxf
from floorlab3d.walls import find_wall_pieces

def attach(d, layers):
    pieces, _ = find_wall_pieces(d, layers)
    return attach_openings(pieces, d, layers)

def run(make, **kw):
    d = read_dxf(make(**kw))
    layers = LayerMap(["A-WALL"], ["A-DOOR"], ["A-GLAZ"])
    return attach(d, layers)

def lines(*pairs, group="W"):
    return [Segment(f"{group}{i}", a, b, group) for i, (a, b) in enumerate(pairs)]

L = LayerMap(["W"], ["D"], ["G"])

def test_truth_counts(make):
    walls, ops, notes = run(make)
    assert len(walls) == 7
    assert sorted(o.kind for o in ops) == ["door"] * 4 + ["window"] * 4
    assert notes == []

def test_positions_and_widths(make):
    walls, ops, _ = run(make)
    by_id = {w.id: w for w in walls}
    for truth in OPENINGS:
        centre, width, kind = opening_truth(truth)
        assert any(o.kind == kind and math.dist(opening_center(by_id[o.wall_id], o), centre) < 0.01
                   and abs(o.width - width) < 0.01 for o in ops), truth

def test_gap_without_symbol_stays_open(make):
    walls, _, notes = run(make, drop_layer="A-GLAZ")
    assert any(n.code == "gap" for n in notes) and len(walls) > 7

def test_symbol_away_from_walls_is_reported():
    d = Drawing(segments=lines(((0, 0), (3, 0)), ((0, .2), (3, .2))), arcs=[Arc("a", (10, 10), .9, 0, 90, "D")])
    _, ops, notes = attach(d, L)
    assert ops == [] and notes[0].code == "unattached_opening"

def test_window_on_unbroken_wall():
    d = Drawing(segments=lines(((0, 0), (4, 0)), ((0, .2), (4, .2))) + lines(((1, .1), (2, .1)), group="G"))
    walls, ops, notes = attach(d, L)
    assert [(o.kind, round(o.width, 3)) for o in ops] == [("window", 1.0)] and notes == []

def test_door_flush_against_a_corner():
    # wall along y=0 stops 0.9 m short of the wall running up x=0..0.2
    d = Drawing(segments=lines(((1.1, 0), (4, 0)), ((1.1, .2), (4, .2)), ((1.1, 0), (1.1, .2)),
                               ((0, -1), (0, 2)), ((.2, -1), (.2, 2))),
                arcs=[Arc("a", (1.1, .1), .9, 90, 180, "D")])
    walls, ops, notes = attach(d, L)
    assert [(o.kind, round(o.width, 3)) for o in ops] == [("door", 0.9)]
