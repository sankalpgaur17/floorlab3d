import math
import pytest
from fastapi.testclient import TestClient
from floorlab3d.dims import detect_unit, find_dimensions, ocr_missing, parse_length
from floorlab3d.read_pdf import read_pdf
from floorlab3d.scale import solve_scale
from floorlab3d.server import app

PPM = 72 / 25.4 * 1000 / 50          # points per metre at 1:50

@pytest.fixture
def client():
    return TestClient(app)

def upload(client, path):
    with open(path, "rb") as f:
        r = client.post("/api/jobs", files={"file": (path.name, f)})
    assert r.status_code == 200, r.text
    return r.json()

def build(client, job, **kw):
    return client.post(f"/api/jobs/{job['job_id']}/build", json={"layers": job["guess"], **kw})

@pytest.mark.parametrize("text,unit,metres", [
    ("3500", "mm", 3.5), ("350", "cm", 3.5), ("3.5", "m", 3.5), ("3'-6\"", "mm", 1.0668),
    ("3,500", "mm", 3.5), ("abc", "mm", None), ("12", "ft", None)])
def test_parse(text, unit, metres):
    assert parse_length(text, unit) == (metres if metres is None else pytest.approx(metres))

def test_detect_unit():
    assert detect_unit(["3500", "900"]) == "mm"
    assert detect_unit(["3.50", "0.90"]) == "m"
    assert detect_unit(["11'-6\"", "3'"]) == "ft"

def test_reads_all_eight_and_solves_scale(pdf):
    dims = find_dimensions(read_pdf(pdf()))
    assert sorted(d.raw for d in dims) == ["3000", "4000", "4000", "4500", "4500", "5000", "7000", "9000"]
    scale, flagged = solve_scale(dims)
    assert scale == pytest.approx(PPM, rel=0.005) and flagged == []

def test_one_misread_is_flagged_and_does_not_skew(pdf):
    dims = find_dimensions(read_pdf(pdf(labels={4: "4800"})))
    scale, flagged = solve_scale(dims)
    assert scale == pytest.approx(PPM, rel=0.005)
    assert [d.raw for d in dims if d.id in flagged] == ["4800"]

def test_end_to_end_pdf_matches_truth(client, pdf):
    job = upload(client, pdf())
    assert job["unit"] == "mm" and job["scale"] == pytest.approx(PPM, rel=0.005) and len(job["dimensions"]) == 8
    out = build(client, job).json()
    b = out["building"]
    assert len(b["walls"]) == 7 and sorted(o["kind"] for o in b["openings"]) == ["door"] * 4 + ["window"] * 4
    assert sorted(r["name"] for r in b["rooms"]) == ["Bedroom 1", "Bedroom 2", "Kitchen", "Living"]
    assert sorted(round(r["area_m2"], 1) for r in b["rooms"]) == [11.4, 11.4, 13.8, 17.5]
    assert out["report"]["dimension_mismatches"] == [] and out["scale"] == pytest.approx(PPM, rel=0.005)

def test_correction_clears_flag_and_keeps_proportions(client, pdf):
    job = upload(client, pdf(labels={4: "4800"}))
    before = build(client, job).json()["building"]["walls"]
    bad = next(d for d in job["dimensions"] if d["raw"] == "4800")
    assert job["flagged"] == [bad["id"]]
    fixed = client.patch(f"/api/jobs/{job['job_id']}/dimensions/{bad['id']}", json={"raw": "4500"}).json()
    assert fixed["flagged"] == []
    after = build(client, job).json()["building"]["walls"]
    length = lambda w: math.dist(w["path"][0], w["path"][-1])
    ratio = [length(a) / length(b) for a, b in zip(after, before)]
    assert max(ratio) - min(ratio) < 0.001

def test_unreadable_correction_is_400(client, pdf):
    job = upload(client, pdf())
    r = client.patch(f"/api/jobs/{job['job_id']}/dimensions/{job['dimensions'][0]['id']}", json={"raw": "abc"})
    assert r.status_code == 400

def test_implausible_unit_is_noted(client, pdf):
    job = upload(client, pdf(unit="cm"))
    notes = build(client, job).json()["building"]["notes"]
    assert any(n["code"] == "size_implausible" for n in notes)
    client.post(f"/api/jobs/{job['job_id']}/unit", json={"unit": "cm"})
    assert build(client, job).json()["building"]["notes"] == []

def test_no_dimensions_requires_calibration(client, pdf):
    job = upload(client, pdf(no_dimensions=True))
    assert job["scale"] is None
    r = build(client, job)
    assert r.status_code == 400 and "scale" in r.json()["detail"]
    from fixtures import ORIGIN
    client.post(f"/api/jobs/{job['job_id']}/calibrate",
                json={"p1": ORIGIN, "p2": [ORIGIN[0] + 9 * PPM, ORIGIN[1]], "length_m": 9})
    assert len(build(client, job).json()["building"]["walls"]) == 7

def ocr_values(path):
    d = read_pdf(path)
    return sorted(x.value for x in ocr_missing(path, 0, d, find_dimensions(d, "mm"), "mm"))

def test_ocr_reads_path_digits(pdf):
    assert ocr_values(pdf(text_as_paths=True)) == pytest.approx([3.0, 4.0, 4.0, 4.5, 4.5, 5.0, 7.0, 9.0])

def test_ocr_leaves_text_dimensions_alone(pdf):
    assert ocr_values(pdf()) == []

def test_missing_tesseract_is_a_note_not_a_crash(monkeypatch, client, pdf):
    monkeypatch.setattr("pytesseract.pytesseract.tesseract_cmd", "/nonexistent")
    job = upload(client, pdf(text_as_paths=True))
    assert job["scale"] is None and any(n["code"] == "ocr_missing" for n in job["notes"])

def test_end_to_end_outlined_numbers(client, pdf):
    job = upload(client, pdf(text_as_paths=True))
    assert {d["source"] for d in job["dimensions"]} == {"ocr"} and job["flagged"] == []
    assert len(build(client, job).json()["building"]["walls"]) == 7
