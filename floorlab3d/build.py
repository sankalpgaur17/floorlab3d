"""Drawing + chosen layers -> Building."""
from .lengths import parse_length
from .model import Building, Drawing, LayerMap, Note
from .openings import attach_openings
from .rooms import find_rooms
from .walls import find_wall_pieces

def build(drawing: Drawing, layers: LayerMap) -> Building:
    if not drawing.units_per_metre:
        raise ValueError("The drawing's units are not known. Choose the units first.")
    pieces, notes = find_wall_pieces(drawing, layers)
    walls, openings, more = attach_openings(pieces, drawing, layers)
    notes += more
    rooms, more = find_rooms(walls, [l for l in drawing.labels if parse_length(l.text) is None])
    notes += more
    # judged on the linework: with wrong units no walls are found at all
    points = [p for s in drawing.segments if s.group in layers.walls for p in (s.a, s.b)]
    if points:
        xs, ys = zip(*points)
        size = max(max(xs) - min(xs), max(ys) - min(ys))
        if not 2 <= size <= 200:
            notes.append(Note("size_implausible", f"The plan is {size:.2f} m across. Check the units."))
    if not walls:
        notes.append(Note("no_walls", "No walls were found. Check which layers hold the walls."))
    notes += [Note("dimension_unread", f"Dimension text '{d.raw}' could not be read.", [d.id])
              for d in drawing.dimensions if d.value is None]
    notes += [n for n in drawing.notes if n.code != "units_missing"]
    return Building(walls, openings, rooms, notes)
