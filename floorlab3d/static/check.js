// The check screen and the page controls. Everything shown comes from the server.
import { renderView } from './view3d.js';

const $ = (s) => document.querySelector(s);
const svg = $('#check');
let job = null;
let area = null;
let box = null;       // current viewBox [x, y, w, h], y already flipped
let shown = null;     // what is on the check screen: lines, building, scale, dimensions
let picking = null;   // points chosen so far while setting the scale

const el = (name, attrs = {}, text) => {
  const node = document.createElementNS('http://www.w3.org/2000/svg', name);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text !== undefined) node.textContent = text;
  return node;
};
const html = (name, text, parent) => {
  const node = document.createElement(name);
  if (text !== undefined) node.textContent = text;
  parent?.append(node);
  return node;
};
const flip = (p) => `${p[0]},${-p[1]}`;
const setBox = () => svg.setAttribute('viewBox', box.join(' '));

function fit(lines) {
  let xs = [Infinity, -Infinity], ys = [Infinity, -Infinity];
  for (const line of lines) for (const [x, y] of line.points) {
    xs = [Math.min(xs[0], x), Math.max(xs[1], x)];
    ys = [Math.min(ys[0], -y), Math.max(ys[1], -y)];
  }
  if (!isFinite(xs[0])) return;
  const pad = Math.max(xs[1] - xs[0], ys[1] - ys[0]) * 0.08;
  box = [xs[0] - pad, ys[0] - pad, xs[1] - xs[0] + 2 * pad, ys[1] - ys[0] + 2 * pad];
  setBox();
}

export function renderCheck(svgEl, result) {
  svgEl.replaceChildren();
  const stroke = { fill: 'none', 'vector-effect': 'non-scaling-stroke' };
  const k = result.kind === 'pdf' ? result.scale : 1;    // PDF screens are drawn in points
  const building = result.building && {
    ...result.building,
    walls: result.building.walls.map((w) => ({ ...w, thickness: w.thickness * k, path: w.path.map(([x, y]) => [x * k, y * k]) })),
    openings: result.building.openings.map((o) => ({ ...o, offset: o.offset * k, width: o.width * k })),
    rooms: result.building.rooms.map((r) => ({ ...r, polygon: r.polygon.map(([x, y]) => [x * k, y * k]) })),
  };
  if (building) {
    for (const w of building.walls)
      svgEl.append(el('polyline', { points: w.path.map(flip).join(' '), fill: 'none', stroke: w.glazed ? '#1d8fd1' : '#44515f',
        'stroke-width': w.thickness, 'stroke-linecap': 'square', opacity: 0.35, class: 'wall' }));
    for (const o of building.openings) {
      const wall = building.walls.find((w) => w.id === o.wall_id);
      svgEl.append(el('polyline', { points: [pointAt(wall.path, o.offset), pointAt(wall.path, o.offset + o.width)].map(flip).join(' '),
        fill: 'none', stroke: o.kind === 'door' ? '#b45309' : '#1d8fd1', 'stroke-width': wall.thickness, opacity: 0.7 }));
    }
  }
  for (const line of result.lines)
    svgEl.append(el('polyline', { ...stroke, points: line.points.map(flip).join(' '), stroke: '#8a95a3', 'data-id': line.id, 'data-group': line.group }));
  if (building) {
    const size = box ? box[2] / 55 : 0.2;
    for (const r of building.rooms) {
      const xs = r.polygon.map((p) => p[0]), ys = r.polygon.map((p) => p[1]);
      const x = (Math.min(...xs) + Math.max(...xs)) / 2, y = -(Math.min(...ys) + Math.max(...ys)) / 2;
      svgEl.append(el('text', { x, y, 'text-anchor': 'middle', 'font-size': size }, r.name));
      svgEl.append(el('text', { x, y: y + size * 1.2, 'text-anchor': 'middle', 'font-size': size * 0.85, fill: '#66727f' },
        `${r.area_m2.toFixed(2)} m²`));
    }
    for (const note of building.notes) highlight(note.source_ids, '#f59e0b', 'flag');
  }
  for (const d of result.dimensions ?? []) {
    const [x, y] = [d.text_pos[0], -d.text_pos[1]];
    const upright = Math.abs(d.p2[1] - d.p1[1]) > Math.abs(d.p2[0] - d.p1[0]);
    const bad = result.flagged.includes(d.id) || d.value === null;
    const text = el('text', { x, y, 'text-anchor': 'middle', 'dominant-baseline': 'middle', 'font-size': 11,
      class: bad ? 'dim flagged' : 'dim', transform: upright ? `rotate(-90 ${x} ${y})` : '' }, d.raw);
    text.addEventListener('click', (e) => editDimension(d, e));
    svgEl.append(text);
  }
  if (area) svgEl.append(el('rect', { x: area[0], y: -area[3], width: area[2] - area[0], height: area[3] - area[1],
    ...stroke, stroke: '#2563eb', 'stroke-dasharray': '6 4' }));
}

function pointAt(path, s) {
  for (let i = 1; i < path.length; i++) {
    const [a, b] = [path[i - 1], path[i]];
    const d = Math.hypot(b[0] - a[0], b[1] - a[1]);
    if (s <= d || i === path.length - 1) return [a[0] + (b[0] - a[0]) * s / d, a[1] + (b[1] - a[1]) * s / d];
    s -= d;
  }
}

function highlight(ids, colour, cls) {
  for (const id of ids) {
    const node = svg.querySelector(`[data-id="${CSS.escape(id)}"]`);
    if (!node) continue;
    node.setAttribute('stroke', colour);
    node.setAttribute('stroke-width', 4);
    node.classList.add(cls);
    svg.append(node);
  }
}

function renderReport(report, building) {
  const div = $('#report');
  div.replaceChildren();
  const figures = html('div', undefined, div);
  figures.className = 'figures';
  for (const text of [`Walls ${report.walls}`, `Glass walls ${report.glass_walls}`, `Rooms ${building.rooms.length}`, `Doors ${report.doors}`, `Windows ${report.windows}`,
    `Largest wall offset ${(report.max_face_offset_m * 100).toFixed(1)} cm`,
    `Dimension mismatches ${report.dimension_mismatches.length}`, `Unused wall lines ${report.unused_lines}`]) {
    html('span', text, figures);
    figures.append(' ');
  }
  const h = report.assumed_heights;
  html('p', `Assumed heights: wall ${h.wall} m, door ${h.door} m, window ${h.sill} to ${h.head} m.`, div).className = 'hint';
  const list = html('ul', undefined, div);
  for (const m of report.dimension_mismatches)
    html('li', `Dimension says ${m.written_m} m but is drawn ${m.drawn_m} m.`, list);
  for (const note of building.notes) {
    const item = html('li', note.message, list);
    item.onclick = () => highlight(note.source_ids, '#dc2626', 'picked');
  }
  if (!list.children.length) html('p', 'Nothing was left unread on the chosen layers.', div);
}

// a small box near the pointer asking for one value
function ask(title, value, event) {
  const form = $('#entry');
  $('#entry-title').textContent = title;
  $('#entry-value').value = value;
  Object.assign(form.style, { left: `${Math.min(event.clientX, innerWidth - 260)}px`, top: `${Math.min(event.clientY + 12, innerHeight - 90)}px` });
  form.hidden = false;
  $('#entry-value').select();
  return new Promise((resolve) => {
    form.onsubmit = (e) => { e.preventDefault(); form.hidden = true; resolve($('#entry-value').value); };
    $('#entry-cancel').onclick = () => { form.hidden = true; resolve(null); };
  });
}

const post = (url, body, method = 'POST') =>
  call(url, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

function update(state) {          // new readings or scale: the built model no longer matches
  Object.assign(shown, state, { building: null });
  renderCheck(svg, shown);
  renderView($('#view'), null);
  scaleState();
  $('#report').textContent = 'Press Build 3D to see the result.';
}

function scaleState() {
  const n = shown.flagged.length;
  $('#scale-state').textContent = !shown.scale ? 'Scale not known yet.'
    : n ? `Scale set. ${n} dimension(s) disagree: check the highlighted ones.` : 'Scale set.';
}

async function editDimension(d, event) {
  const raw = await ask('What does this dimension say?', d.raw, event);
  if (raw === null) return;
  const state = await post(`/api/jobs/${job.job_id}/dimensions/${d.id}`, { raw }, 'PATCH');
  if (state) update(state);
}

function snap(p) {
  let best = null, reach = box[2] / 80;
  for (const line of shown.lines) for (const [x, y] of [line.points[0], line.points.at(-1)]) {
    const d = Math.hypot(x - p[0], y - p[1]);
    if (d < reach) [best, reach] = [[x, y], d];
  }
  return best ?? p;
}

async function pickPoint(point, event) {
  picking.push(snap(point));
  svg.append(el('circle', { cx: picking.at(-1)[0], cy: -picking.at(-1)[1], r: box[2] / 200, fill: '#dc2626' }));
  if (picking.length < 2) { $('#scale-state').textContent = 'Now click the second point.'; return; }
  const [p1, p2] = picking;
  picking = null;
  const unit = $('#unit').value;
  const typed = await ask(`Real length between the points (${unit === 'ft' ? "feet and inches, such as 29'-6\"" : unit})`, '', event);
  const length_m = typed === null ? null : metres(typed, unit);
  if (!length_m) {
    if (typed !== null) $('#error').textContent = `'${typed}' is not a length.`;
    update({});
    return;
  }
  const state = await post(`/api/jobs/${job.job_id}/calibrate`, { p1, p2, length_m });
  if (state) update(state);
}

function metres(text, unit) {
  const feet = text.trim().match(/^(\d+(?:\.\d+)?)\s*'\s*-?\s*(?:(\d+(?:\.\d+)?)\s*"?)?$/);
  if (feet) return Number(feet[1]) * 0.3048 + Number(feet[2] ?? 0) * 0.0254;
  const value = Number(text.trim().replace(',', '.'));
  return value > 0 ? value * { mm: 0.001, cm: 0.01, m: 1, ft: 0.3048 }[unit] : null;
}

$('#calibrate').onclick = () => { picking = []; $('#scale-state').textContent = 'Click the first point on the drawing.'; };
$('#unit').onchange = async () => {
  const state = await post(`/api/jobs/${job.job_id}/unit`, { unit: $('#unit').value });
  if (state) update(state);
};

async function call(url, options) {
  $('#error').textContent = '';
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    $('#error').textContent = typeof data.detail === 'string' ? data.detail : 'The request failed.';
    return null;
  }
  return data;
}

function layerPickers(groups, guess) {
  const div = $('#layers');
  div.replaceChildren();
  for (const [kind, title] of [['walls', 'Walls'], ['doors', 'Doors'], ['windows', 'Windows'], ['rooms', 'Room outlines']]) {
    const set = html('fieldset', undefined, div);
    html('legend', title, set);
    for (const group of groups) {
      const label = html('label', undefined, set);
      const input = html('input', undefined, label);
      Object.assign(input, { type: 'checkbox', value: group, checked: (guess[kind] ?? []).includes(group) });
      input.dataset.kind = kind;
      label.append(' ' + group);
      label.onmouseenter = () => svg.querySelectorAll('[data-group]').forEach((n) =>
        n.setAttribute('stroke', n.dataset.group === group ? '#dc2626' : '#8a95a3'));
      label.onmouseleave = () => svg.querySelectorAll('[data-group]').forEach((n) => n.setAttribute('stroke', '#8a95a3'));
    }
  }
}

const chosen = (kind) => [...document.querySelectorAll(`input[data-kind="${kind}"]:checked`)].map((i) => i.value);

$('#file').onchange = async (event) => {
  const file = event.target.files[0];
  if (!file) return;
  const body = new FormData();
  body.append('file', file);
  $('#setup').hidden = true;
  body.append('page', Math.max(0, Number($('#page').value || 1) - 1));
  $('#entry').hidden = true;
  picking = null;
  const data = await call('/api/jobs', { method: 'POST', body });
  if (!data) return;
  job = data;
  area = null;
  $('#clear-area').hidden = true;
  layerPickers(data.groups, data.guess);
  const units = $('#units');
  units.value = [...units.options].find((o) => Math.abs(Number(o.value) - data.units_per_metre) < 1e-6)?.value ?? '';
  $('#setup').hidden = false;
  shown = data;
  const isPdf = data.kind === 'pdf';
  $('#pdf-row').hidden = !isPdf;
  $('#units-row').hidden = isPdf;
  if (isPdf) { $('#unit').value = data.unit; scaleState(); }
  fit(data.lines);
  renderCheck(svg, data);
  renderView($('#view'), null);
  $('#report').textContent = data.notes.map((n) => n.message).join(' ') || 'Check the layers, then press Build 3D.';
};

$('#build').onclick = async () => {
  const units = Number($('#units').value) || null;
  const heights = Object.fromEntries(['wall', 'door', 'sill', 'head'].map((k) => [k, Number($(`#h-${k}`).value)]));
  const data = await call(`/api/jobs/${job.job_id}/build`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ layers: { walls: chosen('walls'), doors: chosen('doors'), windows: chosen('windows'), rooms: chosen('rooms'), area },
      units_per_metre: units, heights, area_upm: shown.display_upm }),
  });
  if (!data) return;
  if (area && data.kind !== 'pdf' && shown.kind !== 'pdf') area = area.map((v) => v * shown.display_upm / data.display_upm);
  shown = { ...shown, ...data };
  fit(data.lines);
  renderCheck(svg, shown);
  renderView($('#view'), shown);
  renderReport(data.report, data.building);
};

$('#clear-area').onclick = () => { area = null; $('#clear-area').hidden = true; svg.querySelector('rect')?.remove(); };

// pan, zoom, and shift-drag to choose an area
const toDrawing = (e) => new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
svg.addEventListener('wheel', (e) => {
  if (!box) return;
  e.preventDefault();
  const p = toDrawing(e), f = e.deltaY > 0 ? 1.15 : 1 / 1.15;
  box = [p.x - (p.x - box[0]) * f, p.y - (p.y - box[1]) * f, box[2] * f, box[3] * f];
  setBox();
}, { passive: false });
let drag = null;
svg.addEventListener('pointerdown', (e) => {
  if (!box || e.target.classList.contains('dim')) return;
  if (picking) { const p = toDrawing(e); pickPoint([p.x, -p.y], e); return; }
  drag = { start: toDrawing(e), select: e.shiftKey };
  svg.setPointerCapture(e.pointerId);
});
svg.addEventListener('pointermove', (e) => {
  if (!drag) return;
  const p = toDrawing(e), s = drag.start;
  if (drag.select) {
    area = [Math.min(s.x, p.x), -Math.max(s.y, p.y), Math.max(s.x, p.x), -Math.min(s.y, p.y)];
    let rect = svg.querySelector('rect') ?? el('rect', { fill: 'none', stroke: '#2563eb', 'vector-effect': 'non-scaling-stroke' });
    for (const [k, v] of Object.entries({ x: area[0], y: -area[3], width: area[2] - area[0], height: area[3] - area[1] }))
      rect.setAttribute(k, v);
    svg.append(rect);
    $('#clear-area').hidden = false;
  } else {
    box[0] -= p.x - s.x;
    box[1] -= p.y - s.y;
    setBox();
  }
});
svg.addEventListener('pointerup', () => { drag = null; });
