"""Local web server. The browser only draws what is computed here."""
import tempfile
import uuid
from collections import OrderedDict
from dataclasses import asdict
from pathlib import Path
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from .build import build
from .geometry3d import wall_boxes
from .guess import guess_layers
from .model import Heights, LayerMap
from .read_dxf import read_dxf
from .report import make_report

MAX_BYTES = 50 * 1024 * 1024
MAX_JOBS = 20

app = FastAPI(title="floorlab3d")
jobs: "OrderedDict[str, dict]" = OrderedDict()
workdir = tempfile.TemporaryDirectory(prefix="floorlab3d-")

class Layers(BaseModel):
    walls: list[str]
    doors: list[str]
    windows: list[str]
    area: tuple[float, float, float, float] | None = None

class HeightsIn(BaseModel):
    wall: float = 2.7
    door: float = 2.1
    sill: float = 0.9
    head: float = 2.1

class BuildIn(BaseModel):
    layers: Layers
    units_per_metre: float | None = None
    heights: HeightsIn = HeightsIn()

def get_job(job_id):
    if job_id not in jobs:
        raise HTTPException(404, "This upload has expired. Upload the file again.")
    return jobs[job_id]

def linework(drawing):
    lines = [{"id": s.id, "group": s.group, "points": [s.a, s.b]} for s in drawing.segments]
    lines += [{"id": a.id, "group": a.group,
               "points": [a.point(a.start_deg + a.sweep * i / 16) for i in range(17)]} for a in drawing.arcs]
    return lines

def load(job, units_per_metre=None):
    return read_dxf(job["path"], units_per_metre)

@app.post("/api/jobs")
async def create_job(file: UploadFile):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix == ".dwg":
        raise HTTPException(400, "DWG is not supported. Export to DXF from your CAD program.")
    if suffix != ".dxf":
        raise HTTPException(400, "Upload a DXF file.")
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(400, "The file is larger than 50 MB.")
    job_id = uuid.uuid4().hex
    path = Path(workdir.name) / (job_id + suffix)
    path.write_bytes(data)
    job = {"path": path}
    try:
        drawing = load(job)
    except ValueError as e:
        path.unlink()
        raise HTTPException(400, str(e)) from None
    jobs[job_id] = job
    while len(jobs) > MAX_JOBS:
        jobs.popitem(last=False)[1]["path"].unlink(missing_ok=True)
    return {"job_id": job_id, "groups": drawing.groups, "guess": asdict(guess_layers(drawing)),
            "units_per_metre": drawing.units_per_metre, "notes": [asdict(n) for n in drawing.notes],
            "lines": linework(drawing)}

@app.post("/api/jobs/{job_id}/build")
def build_job(job_id: str, body: BuildIn):
    job = get_job(job_id)
    h = body.heights
    if not (0 < h.door <= h.wall and 0 <= h.sill < h.head <= h.wall):
        raise HTTPException(400, "Check the heights: doors and windows must fit inside the wall.")
    if body.units_per_metre is not None and body.units_per_metre <= 0:
        raise HTTPException(400, "Units must be positive.")
    heights = Heights(**h.model_dump())
    try:
        drawing = load(job, body.units_per_metre)
        building = build(drawing, LayerMap(**body.layers.model_dump()))
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    return {"building": asdict(building), "boxes": wall_boxes(building, heights),
            "report": make_report(drawing, building, heights), "lines": linework(drawing)}

static = Path(__file__).parent / "static"
static.mkdir(exist_ok=True)
app.mount("/", StaticFiles(directory=static, html=True), name="static")

def main():
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)

if __name__ == "__main__":
    main()
