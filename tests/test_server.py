import pytest
from fastapi.testclient import TestClient
from floorlab3d.server import app

@pytest.fixture
def client():
    return TestClient(app)

def upload(client, path):
    with open(path, "rb") as f:
        return client.post("/api/jobs", files={"file": (path.name, f)})

def test_upload_then_build(client, make):
    job = upload(client, make()).json()
    assert job["guess"]["walls"] == ["A-WALL"] and job["units_per_metre"] == 1000
    out = client.post(f"/api/jobs/{job['job_id']}/build",
                      json={"layers": job["guess"], "units_per_metre": 1000}).json()
    assert len(out["building"]["walls"]) == 7 and out["boxes"] and out["lines"]
    assert out["report"]["doors"] == 4

def test_choosing_units_rescales(client, make):
    job = upload(client, make(insunits=0)).json()
    url = f"/api/jobs/{job['job_id']}/build"
    r = client.post(url, json={"layers": job["guess"]})
    assert r.status_code == 400 and "units" in r.json()["detail"]
    out = client.post(url, json={"layers": job["guess"], "units_per_metre": 1000}).json()
    assert len(out["building"]["walls"]) == 7

@pytest.mark.parametrize("name", ["a.dwg", "a.dxf", "a.txt"])
def test_bad_files_are_400(client, tmp_path, name):
    (tmp_path / name).write_bytes(b"not a drawing")
    r = upload(client, tmp_path / name)
    assert r.status_code == 400 and r.json()["detail"]

def test_unknown_job_is_404(client):
    assert client.post("/api/jobs/nope/build", json={"layers": {"walls": [], "doors": [], "windows": []}}).status_code == 404

@pytest.mark.parametrize("heights", [{"wall": -1}, {"sill": 2.5}])
def test_impossible_heights_are_400(client, make, heights):
    job = upload(client, make()).json()
    r = client.post(f"/api/jobs/{job['job_id']}/build", json={"layers": job["guess"], "heights": heights})
    assert r.status_code == 400
