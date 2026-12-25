"""Drawing + chosen layers -> Building."""
from collections import Counter
from statistics import median
from .lengths import parse_length
from .model import Building, Drawing, LayerMap, Note
from .openings import attach_openings
from .rooms import find_rooms, outlined_rooms
from .walls import find_wall_pieces, inside

def build(drawing: Drawing, layers: LayerMap) -> Building:
    if not drawing.units_per_metre:
        raise ValueError("The drawing's units are not known. Choose the units first.")
    pieces, notes = find_wall_pieces(drawing, layers)
    walls, openings, more = attach_openings(pieces, drawing, layers)
    notes += more
    labels = [l for l in drawing.labels if parse_length(l.text) is None and inside(layers.area, l.pos)]
    rooms = outlined_rooms([ring for group, ring in drawing.outlines
                            if group in layers.rooms and all(inside(layers.area, p) for p in ring)], labels)
    if not rooms:
        rooms, more = find_rooms(walls, labels)
        notes += more
    # judged on the linework: with wrong units no walls are found at all
    points = [p for s in drawing.segments if s.group in layers.walls and inside(layers.area, s.a) and inside(layers.area, s.b)
              for p in (s.a, s.b)]
    if points:
        xs, ys = zip(*points)
        size = max(max(xs) - min(xs), max(ys) - min(ys))
        if not 2 <= size <= 200:
            notes.append(Note("size_implausible", f"The plan is {size:.2f} m across. Check the units."))
    if not walls:
        notes.append(Note("no_walls", "No walls were found. Check which layers hold the walls."))
    if walls and not rooms:
        notes.append(Note("no_rooms", "No closed room was found. Check the layers, the units and the walls."))
    swings = [a.radius for a in drawing.arcs if a.group in layers.doors and 45 <= a.sweep <= 135]
    if swings and not 0.45 <= median(swings) <= 1.6:
        notes.append(Note("size_implausible", f"Door swings would be {median(swings):.2f} m wide. Check the units."))
    chosen = {*layers.walls, *layers.doors, *layers.windows}
    for (kind, group), n in Counter(x for x in drawing.skipped if x[1] in chosen).items():
        notes.append(Note("skipped_objects", f"{n} {kind} object(s) on layer {group} were not read. Check for gaps."))
    if drawing.missing:
        notes.append(Note("missing_reference", "Referenced drawing(s) are not in this file: "
                                               f"{', '.join(sorted(set(drawing.missing)))}. Bind them in CAD."))
    for group in drawing.hidden:
        if group in drawing.groups and group not in chosen and "wall" in group.lower():
            notes.append(Note("hidden_layer", f"Layer {group} is off or frozen and was left out."))
    notes += [Note("dimension_unread", f"Dimension text '{d.raw}' could not be read.", [d.id])
              for d in drawing.dimensions if d.value is None]
    notes += [n for n in drawing.notes if n.code != "units_missing"]
    return Building(walls, openings, rooms, notes)
