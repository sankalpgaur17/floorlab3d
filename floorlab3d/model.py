"""Data shared by the readers and the builder. Metres, y up."""
from dataclasses import dataclass, field
import math

Point = tuple[float, float]

@dataclass
class Segment:
    id: str; a: Point; b: Point; group: str

@dataclass
class Arc:
    id: str; center: Point; radius: float; start_deg: float; end_deg: float; group: str

    def point(self, deg: float) -> Point:
        r = math.radians(deg)
        return (self.center[0] + self.radius * math.cos(r), self.center[1] + self.radius * math.sin(r))

    @property
    def sweep(self) -> float:
        return (self.end_deg - self.start_deg) % 360 or 360

@dataclass
class Block:
    id: str; name: str; insert: Point; rotation_deg: float
    bbox: tuple[float, float, float, float]; group: str
    points: list[Point] = field(default_factory=list)

@dataclass
class Label:
    id: str; text: str; pos: Point; group: str
    size: float = 0.0; angle: float = 0.0     # filled in by the PDF reader

@dataclass
class Dimension:
    id: str; value: float | None; raw: str; p1: Point; p2: Point; text_pos: Point; source: str

@dataclass
class Note:
    code: str; message: str; source_ids: list[str] = field(default_factory=list)

@dataclass
class Drawing:
    segments: list[Segment] = field(default_factory=list)
    arcs: list[Arc] = field(default_factory=list)
    blocks: list[Block] = field(default_factory=list)
    labels: list[Label] = field(default_factory=list)
    dimensions: list[Dimension] = field(default_factory=list)
    units_per_metre: float | None = None
    groups: list[str] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)
    marks: list[Point] = field(default_factory=list)   # arrow heads and other small fills
    skipped: list[tuple[str, str]] = field(default_factory=list)    # (object type, group) not read
    outlines: list[tuple[str, list[Point]]] = field(default_factory=list)   # closed polylines: (group, points)
    missing: list[str] = field(default_factory=list)   # referenced drawings that are not in the file
    hidden: list[str] = field(default_factory=list)    # groups switched off or frozen in CAD

@dataclass
class LayerMap:
    walls: list[str]; doors: list[str]; windows: list[str]
    area: tuple[float, float, float, float] | None = None
    rooms: list[str] = field(default_factory=list)   # groups holding room outlines

@dataclass
class Wall:
    id: str; path: list[Point]; thickness: float; source_ids: list[str] = field(default_factory=list)
    glazed: bool = False      # a glass partition, floor to ceiling

    @property
    def length(self) -> float:
        return sum(math.dist(a, b) for a, b in zip(self.path, self.path[1:]))

    def point_at(self, s: float) -> Point:
        for a, b in zip(self.path, self.path[1:]):
            d = math.dist(a, b)
            if s <= d or b == self.path[-1]:
                f = s / d if d else 0
                return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
            s -= d
        return self.path[-1]

@dataclass
class Opening:
    id: str; kind: str; wall_id: str; offset: float; width: float
    source_ids: list[str] = field(default_factory=list)

@dataclass
class Room:
    id: str; name: str; polygon: list[Point]; area_m2: float
    use: str = ""

@dataclass
class Building:
    walls: list[Wall]; openings: list[Opening]; rooms: list[Room]; notes: list[Note]

@dataclass
class Heights:
    wall: float = 2.7; door: float = 2.1; sill: float = 0.9; head: float = 2.1

def opening_center(wall: Wall, opening: Opening) -> Point:
    return wall.point_at(opening.offset + opening.width / 2)
