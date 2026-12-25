import time
import ezdxf
import pytest
from fixtures import ROOMS
from floorlab3d.build import build
from floorlab3d.guess import guess_layers
from floorlab3d.model import Heights
from floorlab3d.read_dxf import read_dxf
from floorlab3d.report import make_report

def built(make, units=None, **kw):
    d = read_dxf(make(**kw), units_per_metre=units)
    return d, build(d, guess_layers(d))

def test_rooms_match_truth(make):
    _, b = built(make)
    assert sorted(r.name for r in b.rooms) == sorted(ROOMS)
    for r in b.rooms:
        assert r.area_m2 == pytest.approx(ROOMS[r.name], abs=0.02)
    assert b.notes == []

def test_rotated_rooms_keep_their_areas(make):
    _, b = built(make, rotate_deg=37)
    assert {r.name: round(r.area_m2, 1) for r in b.rooms} == {k: round(v, 1) for k, v in ROOMS.items()}

def test_report_clean_fixture(make):
    d, b = built(make)
    r = make_report(d, b, Heights())
    assert r["max_face_offset_m"] <= 0.01 and r["dimension_mismatches"] == []
    assert (r["walls"], r["doors"], r["windows"], r["unused_lines"]) == (7, 4, 4, 0)
    assert r["assumed_heights"]["wall"] == 2.7

def test_wrong_label_listed(make):
    d, b = built(make)
    d.dimensions[0].value *= 1.05
    assert len(make_report(d, b, Heights())["dimension_mismatches"]) == 1

def test_implausible_size_warns(make):
    _, b = built(make, units=1)
    assert any(n.code == "size_implausible" for n in b.notes)

def test_missing_units_stop_the_build(make):
    d = read_dxf(make(insunits=0))
    with pytest.raises(ValueError, match="units"):
        build(d, guess_layers(d))

@pytest.mark.parametrize("text,value", [('3\'-6"', 1.0668), ("approx", None)])
def test_dimension_override_text(tmp_path, text, value):
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4
    doc.modelspace().add_aligned_dim(p1=(0, 0), p2=(1067, 0), distance=300, text=text).render()
    doc.saveas(tmp_path / "d.dxf")
    d = read_dxf(tmp_path / "d.dxf")
    assert d.dimensions[0].value == (value if value is None else pytest.approx(value))
    notes = build(d, guess_layers(d)).notes
    assert any(n.code == "dimension_unread" for n in notes) == (value is None)

def test_builds_within_30_seconds(make):
    start = time.time()
    built(make)
    assert time.time() - start < 30
