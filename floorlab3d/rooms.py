"""Rooms: outlines the drawing already holds, or closed areas between walls."""
import re
from shapely.geometry import LineString, Point as ShPoint, Polygon
from shapely.ops import unary_union
from .model import Label, Note, Room, Wall

def find_rooms(walls: list[Wall], labels: list[Label]):
    if not walls:
        return [], []
    solid = unary_union([LineString(w.path).buffer(w.thickness / 2 + 0.001, cap_style="flat", join_style="mitre")
                         for w in walls])
    holes = [Polygon(r) for p in getattr(solid, "geoms", [solid]) for r in p.interiors]
    rooms, used = [], set()
    for hole in holes:
        area = hole.buffer(0.001, join_style="mitre")      # undo the overlap added above
        if area.area < 0.5:
            continue
        inside = [l for l in labels if area.contains(ShPoint(l.pos))]
        used |= {l.id for l in inside}
        name = inside[0].text if inside else f"Room {len(rooms) + 1}"
        rooms.append(Room(f"r{len(rooms)}", name, list(area.exterior.coords)[:-1], area.area))
    xmin, ymin, xmax, ymax = solid.bounds
    notes = [Note("unclosed_room", f"'{l.text}' is not inside a closed room.", [l.id]) for l in labels
             if l.id not in used and xmin < l.pos[0] < xmax and ymin < l.pos[1] < ymax]
    return rooms, notes

def name_and_use(labels: list[Label]) -> tuple[str, str]:
    """A room tag such as "Room 126A ... FICM: Mechanical", or else the first word label."""
    for l in labels:
        number = re.search(r"\bRoom\s+(\S+)", l.text)
        use = re.search(r"\bFICM:[ \t]*([^\r\n]+)", l.text)
        if number:
            return number[1], use[1].strip() if use else ""
    plain = [l.text for l in labels if len(l.text) <= 30 and "\n" not in l.text]
    return (plain[0] if plain else ""), ""

def outlined_rooms(outlines: list[list], labels: list[Label]) -> list[Room]:
    rooms = []
    for ring in outlines:
        area = Polygon(ring).buffer(0)
        if area.area < 0.2 or area.geom_type != "Polygon":
            continue
        name, use = name_and_use([l for l in labels if area.contains(ShPoint(l.pos))])
        rooms.append(Room(f"r{len(rooms)}", name or f"Room {len(rooms) + 1}", list(area.exterior.coords)[:-1],
                          area.area, use))
    return rooms
