// Where furniture goes, from a room's use. Pure geometry: no drawing here.

export function inside([x, y], polygon) {
  let odd = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const [ax, ay] = polygon[i], [bx, by] = polygon[j];
    if ((ay > y) !== (by > y) && x < (bx - ax) * (y - ay) / (by - ay) + ax) odd = !odd;
  }
  return odd;
}

export function corners({ x, y, angle, w, d }) {
  const c = Math.cos(angle), s = Math.sin(angle);
  return [[-w, -d], [w, -d], [w, d], [-w, d]].map(([a, b]) => [x + (a * c - b * s) / 2, y + (a * s + b * c) / 2]);
}

// first match wins, so the more specific words come first
const KINDS = [
  [/mechanical|electrical|telecom|storage|store|custodial|janitor|server|closet/, 'storage'],
  [/elevator|stair|corridor|circulation|shaft|hall\b/, null],
  [/restroom|toilet|bath|shower|\bwc\b|ensuite/, 'restroom'],
  [/classroom|class\b|lecture|instruction|seminar/, 'classroom'],
  [/conference|meeting|board/, 'conference'],
  [/lab/, 'lab'],
  [/office|workstation|study|admin/, 'office'],
  [/lounge|lobby|waiting|reception|living|lactation/, 'lounge'],
  [/bed/, 'bedroom'],
  [/kitchen|pantry|break|food|vending/, 'kitchen'],
  [/dining|cafe/, 'dining'],
];

export function roomKind(room) {
  const text = `${room.use || ''} ${room.name || ''}`.toLowerCase();
  return KINDS.find(([pattern]) => pattern.test(text))?.[1] ?? null;
}

// the direction of the longest wall, so furniture lines up with it
function roomAngle(polygon) {
  let best = 0, angle = 0;
  polygon.forEach((a, i) => {
    const b = polygon[(i + 1) % polygon.length];
    const length = Math.hypot(b[0] - a[0], b[1] - a[1]);
    if (length > best) { best = length; angle = Math.atan2(b[1] - a[1], b[0] - a[0]); }
  });
  return ((angle % (Math.PI / 2)) + Math.PI / 2) % (Math.PI / 2);
}

const GAP = 0.12;   // clear of the wall face

export function furnish(room, doors) {
  const kind = roomKind(room);
  if (!kind) return [];
  const angle = roomAngle(room.polygon), c = Math.cos(angle), s = Math.sin(angle);
  const local = room.polygon.map(([x, y]) => [x * c + y * s, -x * s + y * c]);
  const xs = local.map((p) => p[0]), ys = local.map((p) => p[1]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const items = [], taken = [];
  if (x1 - x0 < 1.2 || y1 - y0 < 1.2) return [];      // too small to furnish

  // try to put a w by d piece centred on (u, v) in the room's own frame; turn is in quarter turns
  function put(type, u, v, w, d, turn = 0) {
    const [bw, bd] = turn % 2 ? [d, w] : [w, d];
    const points = [];
    for (const i of [-1, 0, 1]) for (const j of [-1, 0, 1]) points.push([u + i * (bw / 2 + 0.04), v + j * (bd / 2 + 0.04)]);
    if (!points.every((p) => inside(p, local))) return false;
    if (taken.some((t) => Math.abs(t.u - u) < (t.w + bw) / 2 && Math.abs(t.v - v) < (t.d + bd) / 2)) return false;
    const [x, y] = [u * c - v * s, u * s + v * c];
    const item = { type, x, y, angle: angle + turn * Math.PI / 2, w, d };
    if (doors.some((door) => {
      const a = door.x * c + door.y * s, b = -door.x * s + door.y * c;
      return Math.hypot(Math.max(Math.abs(a - u) - bw / 2, 0), Math.max(Math.abs(b - v) - bd / 2, 0)) < Math.min(door.width, 1.2) + 0.1;   // no door swings further than this
    })) return false;
    items.push(item);
    taken.push({ u, v, w: bw, d: bd });
    return true;
  }

  // a row of pieces with their backs to one side of the room (0 far, 1 left, 2 near, 3 right)
  function along(side, type, w, d, count = 99, space = 0.1) {
    const flat = side % 2 === 0;
    const from = (flat ? x0 : y0) + w / 2 + GAP, to = (flat ? x1 : y1) - w / 2 - GAP;
    let placed = 0;
    for (let t = from; t <= to && placed < count; t += 0.1) {
      const [u, v] = [[t, y1 - d / 2 - GAP], [x0 + d / 2 + GAP, t], [t, y0 + d / 2 + GAP], [x1 - d / 2 - GAP, t]][side];
      if (put(type, u, v, w, d, side)) { placed++; t += w + space - 0.1; }
    }
    return placed;
  }
  const anywhere = (type, w, d, count, space) => {
    let placed = 0;
    for (let side = 0; side < 4 && placed < count; side++) placed += along(side, type, w, d, count - placed, space);
    return placed;
  };

  // evenly spaced groups across the floor, as many as fit
  function grid(cellW, cellD, group) {
    const nx = Math.floor((x1 - x0 - 0.3) / cellW), ny = Math.floor((y1 - y0 - 0.3) / cellD);
    for (let i = 0; i < nx; i++) for (let j = 0; j < ny; j++) {
      group(x0 + (x1 - x0) * (i + 0.5) / nx, y0 + (y1 - y0) * (j + 0.5) / ny);
    }
  }
  const desk = (u, v) => { if (put('desk', u, v + 0.25, 1.2, 0.6)) put('chair', u, v - 0.35, 0.5, 0.5); };
  const table = (u, v, w, d) => {
    if (!put('table', u, v, w, d)) return false;
    for (let t = -w / 2 + 0.4; t <= w / 2 - 0.3; t += 0.7) {
      put('chair', u + t, v + d / 2 + 0.3, 0.5, 0.5, 2);
      put('chair', u + t, v - d / 2 - 0.3, 0.5, 0.5);
    }
    return true;
  };
  const middle = [(x0 + x1) / 2, (y0 + y1) / 2];

  if (kind === 'office') {
    grid(2.4, 2.4, desk);
    if (!items.some((i) => i.type === 'desk')) {      // too narrow for the grid: put it against a wall
      for (let side = 0; side < 4 && !along(side, 'desk', 1.2, 0.6, 1); side++);
    }
    anywhere('shelf', 0.9, 0.35, 2);
    anywhere('plant', 0.45, 0.45, 1);
  } else if (kind === 'classroom') {
    grid(1.6, 1.6, desk);
  } else if (kind === 'conference' || kind === 'dining') {
    const [w, d] = [Math.min(4.5, (x1 - x0) * 0.55), Math.min(1.4, (y1 - y0) * 0.4)];
    if (w >= 1 && d >= 0.7) table(...middle, w, d);
    anywhere('plant', 0.45, 0.45, 1);
  } else if (kind === 'lab') {
    grid(3, 2.2, (u, v) => { if (put('bench', u, v, 2.2, 0.8)) put('chair', u, v - 0.75, 0.5, 0.5); });
    anywhere('shelf', 0.9, 0.35, 3);
  } else if (kind === 'restroom') {
    along(0, 'toilet', 0.45, 0.7, 6, 0.55);
    along(2, 'basin', 0.6, 0.45, 4, 0.25) || anywhere('basin', 0.6, 0.45, 1);
  } else if (kind === 'storage') {
    anywhere('rack', 1.1, 0.5, 8, 0.15);
  } else if (kind === 'lounge') {
    if (along(0, 'sofa', 2, 0.85, 1)) {
      const sofa = items[items.length - 1];
      const v = -sofa.x * s + sofa.y * c, u = sofa.x * c + sofa.y * s;
      put('coffee', u, v - 1.1, 1, 0.55);
    } else anywhere('sofa', 1.4, 0.8, 1);
    anywhere('armchair', 0.8, 0.8, 2, 0.4);
    anywhere('plant', 0.45, 0.45, 2, 1);
  } else if (kind === 'bedroom') {
    anywhere('bed', 1.5, 2.05, 1) || anywhere('bed', 0.95, 2, 1);
    anywhere('wardrobe', 1.4, 0.6, 1);
    anywhere('nightstand', 0.45, 0.4, 2);
  } else if (kind === 'kitchen') {
    anywhere('counter', 0.9, 0.6, 4, 0);
    table(...middle, 1.2, 0.8);
  }
  return items;
}
