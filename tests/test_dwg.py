"""DWG goes through an outside converter; a stand-in script plays it here."""
import shutil
import stat
import ezdxf
import pytest
from fastapi.testclient import TestClient
from floorlab3d import dwg
from floorlab3d.read_dxf import read_dxf
from floorlab3d.server import app

def fake_converter(tmp_path, monkeypatch, body):
    script = tmp_path / "dwg2dxf"
    script.write_text("#!/bin/sh\n" + body)        # called as: dwg2dxf -y -o OUT IN
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("FLOORLAB3D_DWG2DXF", str(script))

@pytest.fixture
def plan_dwg(tmp_path, monkeypatch, make):
    fake_converter(tmp_path, monkeypatch, 'cp "$4" "$3"\n')
    path = tmp_path / "plan.dwg"
    shutil.copy(make(), path)          # the stand-in "converts" by copying
    return path

def test_dwg_is_converted_and_says_so(plan_dwg):
    d = read_dxf(plan_dwg)
    assert d.units_per_metre == 1000 and "A-WALL" in d.groups
    assert any(n.code == "dwg_converted" for n in d.notes)

def test_server_accepts_dwg(plan_dwg):
    client = TestClient(app)
    with open(plan_dwg, "rb") as f:
        job = client.post("/api/jobs", files={"file": ("plan.dwg", f)}).json()
    out = client.post(f"/api/jobs/{job['job_id']}/build", json={"layers": job["guess"]}).json()
    assert len(out["building"]["walls"]) == 7

def test_converter_errors_are_reported(tmp_path, monkeypatch):
    fake_converter(tmp_path, monkeypatch, "echo broken >&2; exit 1\n")
    (tmp_path / "a.dwg").write_bytes(b"AC1032")
    with pytest.raises(ValueError, match="could not be converted"):
        read_dxf(tmp_path / "a.dwg")

def test_without_a_converter_the_message_says_what_to_do(tmp_path, monkeypatch):
    monkeypatch.setattr(dwg, "find_converter", lambda: None)
    with pytest.raises(ValueError, match="LibreDWG.*export to DXF"):
        read_dxf(tmp_path / "a.dwg")

def in_memory(monkeypatch, tmp_path, fill):
    """Read a document that could not survive being saved, as converters sometimes produce."""
    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 6
    doc.modelspace().add_line((0, 0), (1, 0))
    fill(doc.modelspace())
    monkeypatch.setattr(ezdxf, "readfile", lambda path: doc)
    return read_dxf(tmp_path / "x.dxf")

def test_objects_without_a_layer_are_skipped(monkeypatch, tmp_path):
    from types import SimpleNamespace
    odd = SimpleNamespace(dxf=SimpleNamespace(is_supported=lambda name: False), dxftype=lambda: "SECTIONOBJECT")
    def fill(m):
        monkeypatch.setattr(type(m), "__iter__", lambda self, real=type(m).__iter__: iter([*real(self), odd]))
    d = in_memory(monkeypatch, tmp_path, fill)
    assert len(d.segments) == 1 and d.notes == []

def test_damaged_objects_are_reported_not_dropped_silently(monkeypatch, tmp_path):
    def fill(m):
        m.add_arc((0, 0), 1, 0, 90).dxf.__dict__["extrusion"] = ezdxf.math.Vec3(0, 0, 0)
    d = in_memory(monkeypatch, tmp_path, fill)
    assert len(d.segments) == 1
    assert [n.code for n in d.notes] == ["unreadable_objects"] and "1 " in d.notes[0].message

def test_broken_draw_order_table_is_removed(tmp_path, monkeypatch, make):
    """LibreDWG can write a SORTENTSTABLE that no reader accepts."""
    good = make()
    text = good.read_text(encoding="utf-8")
    broken = "  0\nSORTENTSTABLE\n  5\nFFFF\n100\nAcDbSortentsTable\n330\n1\n331\nAA\n331\nBB\n  0\nENDSEC\n"
    head, _, tail = text.rpartition("  0\nENDSEC\n")        # the last section is OBJECTS
    (tmp_path / "bad.dxf").write_text(head + broken + tail, encoding="utf-8")
    fake_converter(tmp_path, monkeypatch, f'cp "{tmp_path}/bad.dxf" "$3"\n')
    (tmp_path / "a.dwg").write_bytes(b"AC1027")
    d = read_dxf(tmp_path / "a.dwg")
    assert d.units_per_metre == 1000 and "A-WALL" in d.groups and d.blocks

def test_every_layer_off_is_treated_as_a_converter_fault(tmp_path, monkeypatch, make):
    doc = ezdxf.readfile(make())
    for layer in doc.layers:
        layer.off()
    doc.saveas(tmp_path / "off.dxf")
    fake_converter(tmp_path, monkeypatch, f'cp "{tmp_path}/off.dxf" "$3"\n')
    (tmp_path / "a.dwg").write_bytes(b"AC1027")
    assert read_dxf(tmp_path / "a.dwg").hidden == []
