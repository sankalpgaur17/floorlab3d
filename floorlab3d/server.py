"""Local web server. The browser only draws what is computed here."""
import math
import tempfile
import uuid
from collections import OrderedDict
from dataclasses import asdict, replace
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from .build import build
from .dims import detect_unit, find_dimensions, ocr_missing
from .geometry3d import wall_boxes
from .guess import guess_layers, guess_styles
from .lengths import parse_length
from .model import Heights, LayerMap, Note, Wall
from .read_dxf import read_dxf
from .read_pdf import read_pdf
from .report import make_report
from .scale import apply_scale, solve_scale
from .sheet import align, find_floors, outline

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
    rooms: list[str] = []

class HeightsIn(BaseModel):
    wall: float = 2.7
    door: float = 2.1
    sill: float = 0.9
    head: float = 2.1

class BuildIn(BaseModel):
    layers: Layers
    units_per_metre: float | None = None
    heights: HeightsIn = HeightsIn()
    area_upm: float | None = None      # units of the drawing the area was chosen on

def get_job(job_id):
    if job_id not in jobs:
        raise HTTPException(404, "This upload has expired. Upload the file again.")
    return jobs[job_id]

def linework(drawing):
    lines = [{"id": s.id, "group": s.group, "points": [s.a, s.b]} for s in drawing.segments]
    lines += [{"id": a.id, "group": a.group,
               "points": [a.point(a.start_deg + a.sweep * i / 16) for i in range(17)]} for a in drawing.arcs]
    for b in drawing.blocks:
        x0, y0, x1, y1 = b.bbox
        lines.append({"id": b.id, "group": b.group, "points": [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]})
    return lines

def is_pdf(job):
    return job["path"].suffix == ".pdf"

def load(job, units_per_metre=None):
    """DXF comes back in metres; PDF in points, with its dimensions and corrections."""
    if not is_pdf(job):
        return read_dxf(job["path"], units_per_metre)
    drawing = read_pdf(job["path"], job["page"])
    dims = find_dimensions(drawing, job.get("unit"))
    if "ocr" not in job:         # OCR is slow, so once per upload
        try:
            job["ocr"] = ocr_missing(job["path"], job["page"], drawing, dims, job.get("unit") or "mm")
            job["ocr_note"] = None
        except Exception as e:    # missing or failing Tesseract must not stop the upload
            job["ocr"] = []
            job["ocr_note"] = Note("ocr_missing", "Numbers drawn as shapes could not be read "
                                   f"({type(e).__name__}). Is Tesseract installed?")
    if job["ocr_note"]:
        drawing.notes.append(job["ocr_note"])
    dims = dims + [replace(d) for d in job["ocr"]]
    job.setdefault("unit", detect_unit([d.raw for d in dims]))
    for d in dims:
        if d.source == "ocr":
            d.value = parse_length(d.raw, job["unit"])
        if d.id in job["edits"]:
            d.raw, d.source = job["edits"][d.id], "user"
            d.value = parse_length(d.raw, job["unit"])
    drawing.dimensions = dims
    return drawing

def pdf_state(job, drawing):
    solved, flagged = solve_scale(drawing.dimensions)
    return {"unit": job["unit"], "scale": job.get("calibrated") or solved, "flagged": flagged,
            "dimensions": [asdict(d) for d in drawing.dimensions]}

def pdf_job(job_id):
    job = get_job(job_id)
    if not is_pdf(job):
        raise HTTPException(400, "This applies to PDF drawings only.")
    return job

def floors_in(job, drawing, layers):
    if is_pdf(job) or not drawing.units_per_metre:
        return []
    return find_floors(drawing, layers)

@app.post("/api/jobs")
def create_job(file: UploadFile, page: int = Form(0)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in (".dxf", ".dwg", ".pdf"):
        raise HTTPException(400, "Upload a DXF, DWG or PDF file.")
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(400, "The file is larger than 50 MB.")
    job_id = uuid.uuid4().hex
    path = Path(workdir.name) / (job_id + suffix)
    path.write_bytes(data)
    job = {"path": path, "page": page, "edits": {}}
    try:
        drawing = load(job)
    except ValueError as e:
        path.unlink()
        raise HTTPException(400, str(e)) from None
    jobs[job_id] = job
    while len(jobs) > MAX_JOBS:
        jobs.popitem(last=False)[1]["path"].unlink(missing_ok=True)
    guess = guess_styles(drawing) if is_pdf(job) else guess_layers(drawing)
    return {"job_id": job_id, "kind": suffix[1:], "groups": drawing.groups, "guess": asdict(guess),
            "units_per_metre": drawing.units_per_metre, "notes": [asdict(n) for n in drawing.notes],
            "lines": linework(drawing), "display_upm": drawing.units_per_metre or 1,
            "floors": floors_in(job, drawing, guess),
            **(pdf_state(job, drawing) if is_pdf(job) else {})}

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
        source = drawing = load(job, body.units_per_metre)
        layers = body.layers.model_dump()
        state, scale = {}, 1.0
        if is_pdf(job):
            state = pdf_state(job, source)
            scale = state["scale"]
            if not scale:
                raise ValueError("The scale is not known. Correct the dimensions, or pick two points "
                                 "and type the length between them.")
            drawing = apply_scale(source, scale)
            if layers["area"]:        # drawn on screen, so in points
                layers["area"] = tuple(v / scale for v in layers["area"])
        elif layers["area"] and body.area_upm and drawing.units_per_metre:
            layers["area"] = tuple(v * body.area_upm / drawing.units_per_metre for v in layers["area"])
        building = build(drawing, LayerMap(**layers))
        if is_pdf(job):
            paper = 72 / 25.4 * 1000 / scale
            if not 20 <= paper <= 1000:
                building.notes.insert(0, Note("paper_scale", f"This scale would make the drawing 1:{paper:.0f}, "
                                                             "which is unusual. Check the dimension units."))
            if len(source.dimensions) == 1 and not job.get("calibrated"):
                building.notes.insert(0, Note("single_dimension", "The scale rests on one dimension only. "
                                                                  "Check that it was read correctly."))
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    return {"building": asdict(building), "boxes": wall_boxes(building, heights),
            "report": make_report(drawing, building, heights),
            "lines": linework(source), "display_upm": drawing.units_per_metre,
            **state, "scale": scale}

class FloorIn(BuildIn):
    job_id: str
    name: str = ""
    level: int = 0
    terrace: bool = False

class HouseIn(BaseModel):
    floors: list[FloorIn]

@app.post("/api/house")
def build_house(body: HouseIn):
    """Build every floor, and say how far to shift each so that they sit on one another."""
    if not 1 <= len(body.floors) <= 20:
        raise HTTPException(400, "Choose between 1 and 20 floors.")
    floors, below = [], None
    for floor in sorted(body.floors, key=lambda f: f.level):
        heights = floor.heights
        if floor.terrace or "terrace" in floor.name.lower() or "roof" in floor.name.lower():
            heights = HeightsIn(wall=1.0, door=1.0, sill=0.3, head=1.0)     # parapet, not a storey
        request = BuildIn(layers=floor.layers, units_per_metre=floor.units_per_metre,
                          heights=heights, area_upm=floor.area_upm)
        result = build_job(floor.job_id, request)
        walls = [Wall(**w) for w in result["building"]["walls"]]
        ends = [tuple(p) for w in walls if not w.glazed for p in w.path]
        shift = align(below, ends) if below else (0.0, 0.0)
        if ends:
            below = [(x + shift[0], y + shift[1]) for x, y in ends]
        floors.append({**result, "name": floor.name, "level": floor.level, "offset": shift,
                       "outline": outline(walls) if walls else []})
    return {"floors": floors}

class Correction(BaseModel):
    raw: str

class Unit(BaseModel):
    unit: Literal["mm", "cm", "m", "ft"]

class Calibration(BaseModel):
    p1: tuple[float, float]
    p2: tuple[float, float]
    length_m: float

@app.patch("/api/jobs/{job_id}/dimensions/{dim_id}")
def correct_dimension(job_id: str, dim_id: str, body: Correction):
    job = pdf_job(job_id)
    if parse_length(body.raw, job["unit"]) in (None, 0):
        raise HTTPException(400, f"'{body.raw}' is not a length.")
    if dim_id not in {d.id for d in load(job).dimensions}:
        raise HTTPException(404, "There is no such dimension.")
    job["edits"][dim_id] = body.raw.strip()
    job.pop("calibrated", None)
    return pdf_state(job, load(job))

@app.post("/api/jobs/{job_id}/unit")
def set_unit(job_id: str, body: Unit):
    job = pdf_job(job_id)
    job["unit"] = body.unit
    return pdf_state(job, load(job))

@app.post("/api/jobs/{job_id}/calibrate")
def calibrate(job_id: str, body: Calibration):
    job = pdf_job(job_id)
    distance = math.dist(body.p1, body.p2)
    if not (body.length_m > 0 and distance > 1):
        raise HTTPException(400, "Pick two different points and type a length above zero.")
    job["calibrated"] = distance / body.length_m
    return pdf_state(job, load(job))

static = Path(__file__).parent / "static"
static.mkdir(exist_ok=True)
app.mount("/", StaticFiles(directory=static, html=True), name="static")

def main():
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)

if __name__ == "__main__":
    main()
