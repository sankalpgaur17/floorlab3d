import math
import pytest
from floorlab3d.read_dxf import read_dxf

def wall_length(d):
    return sum(math.dist(s.a, s.b) for s in d.segments if s.group == "A-WALL")

def test_reads_metres_and_layers(make):
    d = read_dxf(make())
    assert d.units_per_metre == 1000
    assert {"A-WALL", "A-DOOR", "A-GLAZ"} <= set(d.groups)
    assert max(s.b[0] for s in d.segments if s.group == "A-WALL") == pytest.approx(9.0)

@pytest.mark.parametrize("kw", [{"polylines": True}, {"in_block": True}])
def test_polylines_and_nested_blocks_give_same_wall_length(make, kw):
    assert wall_length(read_dxf(make(**kw))) == pytest.approx(wall_length(read_dxf(make())))

def test_labels_blocks_and_dimensions(make):
    d = read_dxf(make())
    assert {l.text for l in d.labels} >= {"Living", "Kitchen"}
    assert len([b for b in d.blocks if b.group == "A-GLAZ"]) == 4
    assert sorted(round(x.value, 3) for x in d.dimensions) == [3, 4, 4, 4.5, 4.5, 5, 7, 9]

def test_missing_units_are_not_guessed(make):
    d = read_dxf(make(insunits=0))
    assert d.units_per_metre is None and any(n.code == "units_missing" for n in d.notes)

def test_dwg_rejected(tmp_path):
    with pytest.raises(ValueError, match="Export to DXF"):
        read_dxf(tmp_path / "a.dwg")
