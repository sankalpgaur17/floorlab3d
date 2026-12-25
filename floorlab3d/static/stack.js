// Stacking floors and cutting the house open. Pure geometry: no drawing here.

export const SLAB = 0.2;

// the part of a polygon at or beyond y = line (Sutherland-Hodgman against one edge)
export function cutAway(polygon, line) {
  if (polygon.every((p) => p[1] >= line)) return polygon;
  const out = [];
  polygon.forEach((a, i) => {
    const b = polygon[(i + 1) % polygon.length];
    if (a[1] >= line) out.push(a);
    if ((a[1] >= line) !== (b[1] >= line)) out.push([a[0] + (b[0] - a[0]) * (line - a[1]) / (b[1] - a[1]), line]);
  });
  return out.length > 2 ? out : [];
}

// where each floor's surface sits; floors are given lowest first
export function floorHeights(floors, wall, spread) {
  return floors.map((floor, i) => Number((i * (wall + SLAB + spread)).toFixed(3)));
}
