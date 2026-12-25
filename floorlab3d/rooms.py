"""Closed areas between walls."""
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
