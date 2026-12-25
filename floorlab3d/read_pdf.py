"""Vector PDF -> Drawing, in points with y up. Groups are line styles."""
import itertools
import math
import pdfplumber
from .model import Arc, Drawing, Label, Note, Segment

class ScannedPdfError(ValueError):
    pass

def _hex(colour):
    values = colour if isinstance(colour, (list, tuple)) else [colour]
    try:
        v = [float(x) for x in values]
    except (TypeError, ValueError):
        return "#000000"
    if len(v) == 1:
        rgb = v * 3
    elif len(v) == 3:
        rgb = v
    elif len(v) == 4:
        rgb = [(1 - x) * (1 - v[3]) for x in v[:3]]
    else:
        return "#000000"
    return "#" + "".join(f"{round(max(0, min(1, x)) * 255):02x}" for x in rgb)

def _bezier(p0, p1, p2, p3, n=8):
    out = []
    for i in range(1, n + 1):
        t = i / n
        s = 1 - t
        out.append(tuple(s**3 * p0[k] + 3 * s * s * t * p1[k] + 3 * s * t * t * p2[k] + t**3 * p3[k] for k in (0, 1)))
    return out

def _circle(points):
    """Circle through a run of points, or None."""
    a, b, c = points[0], points[len(points) // 2], points[-1]
    d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    if abs(d) < 1e-6:
        return None
    sq = [p[0] ** 2 + p[1] ** 2 for p in (a, b, c)]
    centre = ((sq[0] * (b[1] - c[1]) + sq[1] * (c[1] - a[1]) + sq[2] * (a[1] - b[1])) / d,
              (sq[0] * (c[0] - b[0]) + sq[1] * (a[0] - c[0]) + sq[2] * (b[0] - a[0])) / d)
    r = math.dist(centre, a)
    if any(abs(math.dist(centre, p) - r) > 0.5 for p in points):
        return None
    angle = lambda p: math.degrees(math.atan2(p[1] - centre[1], p[0] - centre[0])) % 360
    start, mid, end = angle(a), angle(b), angle(c)
    if (mid - start) % 360 > (end - start) % 360:       # drawn clockwise
        start, end = end, start
    return centre, r, start, end

def _labels(chars, left, bottom, nid):
    """Words in their own reading direction, whichever way up the page is."""
    by_angle = {}
    for ch in chars:
        a, b = ch["matrix"][0], ch["matrix"][1]
        by_angle.setdefault(round(math.degrees(math.atan2(b, a)) / 90) % 4 * 90, []).append(ch)
    out = []
    for angle, group in by_angle.items():
        ux, uy = round(math.cos(math.radians(angle))), round(math.sin(math.radians(angle)))
        items = []
        for c in group:
            x, y = (c["x0"] + c["x1"]) / 2 - left, bottom - (c["top"] + c["bottom"]) / 2
            w, h = c["x1"] - c["x0"], c["bottom"] - c["top"]
            items.append({"c": c, "x": x, "y": y, "w": w, "h": h, "along": x * ux + y * uy,
                          "line": y * ux - x * uy, "len": w if ux else h, "size": h if ux else w})
        runs = []
        for item in sorted(items, key=lambda i: (round(i["line"]), i["along"])):
            last = runs[-1][-1] if runs else None
            if last and abs(item["line"] - last["line"]) < 1 and \
                    item["along"] - last["along"] - (item["len"] + last["len"]) / 2 < 0.6 * item["size"]:
                runs[-1].append(item)
            else:
                runs.append([item])
        for run in runs:
            text = "".join(i["c"]["text"] for i in run).strip()
            if not text:
                continue
            x = (min(i["x"] - i["w"] / 2 for i in run) + max(i["x"] + i["w"] / 2 for i in run)) / 2
            y = (min(i["y"] - i["h"] / 2 for i in run) + max(i["y"] + i["h"] / 2 for i in run)) / 2
            out.append(Label(nid("t"), text, (x, y), "text", run[0]["size"], float(angle % 180)))
    return out

def read_pdf(path, page: int = 0) -> Drawing:
    try:
        pdf = pdfplumber.open(path)
        pages = len(pdf.pages)
    except Exception as e:
        raise ValueError(f"This is not a readable PDF file ({type(e).__name__}).") from None
    with pdf:
        if not 0 <= page < pages:
            raise ValueError(f"The PDF has {pages} pages.")
        pg = pdf.pages[page]
        left, bottom = pg.bbox[0], pg.bbox[3]      # the visible page need not start at zero
        objects = pg.lines + pg.rects + pg.curves
        covered = sum(i["width"] * i["height"] for i in pg.images)
        if len(objects) < 50 and covered > 0.5 * pg.width * pg.height:
            raise ScannedPdfError("This PDF is a picture (a scan or photo), not a CAD drawing. "
                                  "Export it from your CAD program as PDF or DXF.")
        d = Drawing()
        ids = itertools.count()
        nid = lambda prefix: f"{prefix}{next(ids)}"
        groups = set()
        flip = lambda p: (p[0] - left, bottom - p[1])

        def segment(a, b, group):
            if math.dist(a, b) > 0.01:
                d.segments.append(Segment(nid("s"), a, b, group))

        def curve(run, group):
            points = [run[0][0]]
            for piece in run:
                points += _bezier(*piece)
            fit = _circle(points)
            if fit:
                d.arcs.append(Arc(nid("a"), fit[0], fit[1], fit[2], fit[3], group))
            else:
                for a, b in zip(points, points[1:]):
                    segment(a, b, group)

        curved_fills = 0
        for obj in objects:
            small = obj["width"] <= 12 and obj["height"] <= 12
            if obj.get("stroke"):
                group = f"w{obj.get('linewidth') or 0:.2f} {_hex(obj.get('stroking_color'))}"
                if obj.get("dash") and obj["dash"][0]:
                    group += " dashed"
            elif small:                       # arrow heads and letters, not walls
                d.marks += [flip(p) for p in obj.get("pts", [])]
                continue
            else:
                colour = _hex(obj.get("non_stroking_color"))
                if min(int(colour[i:i + 2], 16) for i in (1, 3, 5)) > 230:
                    continue                  # white background
                if any(command[0] in ("c", "v", "y") for command in obj["path"]):
                    curved_fills += 1
                    continue
                group = f"fill {colour}"      # solid walls are often drawn this way
            groups.add(group)
            current = start = None
            run = []
            for command in obj["path"]:
                op, args = command[0], [flip(p) for p in command[1:]]
                if op in ("c", "v", "y"):
                    if op == "v":
                        args = [current, *args]
                    elif op == "y":
                        args = [args[0], args[1], args[1]]
                    run.append((current, *args))
                    current = args[-1]
                    continue
                if run:
                    curve(run, group)
                    run = []
                if op == "m":
                    current = start = args[0]
                elif op == "l":
                    segment(current, args[0], group)
                    current = args[0]
                elif op == "h" and start and current:
                    segment(current, start, group)
                    current = start
            if run:
                curve(run, group)
        d.labels = _labels(pg.chars, left, bottom, nid)
        if curved_fills:
            d.notes.append(Note("filled_skipped", f"{curved_fills} filled curved shape(s) were not read."))
        d.groups = sorted(groups)
        if pages > 1:
            d.notes.append(Note("more_pages", f"The PDF has {pages} pages. Only page {page + 1} was read."))
        return d
