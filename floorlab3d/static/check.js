// The check screen and the page controls. Everything shown comes from the server.
import { renderView } from './view3d.js';

const $ = (s) => document.querySelector(s);
const svg = $('#check');
let job = null;
let area = null;
let box = null;       // current viewBox [x, y, w, h], y already flipped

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
  const building = result.building;
  if (building) {
    for (const w of building.walls)
      svgEl.append(el('polyline', { points: w.path.map(flip).join(' '), fill: 'none', stroke: '#44515f',
        'stroke-width': w.thickness, 'stroke-linecap': 'square', opacity: 0.35, class: 'wall' }));
    for (const o of building.openings) {
      const wall = building.walls.find((w) => w.id === o.wall_id);
      svgEl.append(el('polyline', { points: [pointAt(wall.path, o.offset), pointAt(wall.path, o.offset + o.width)].map(flip).join(' '),
        fill: 'none', stroke: o.kind === 'door' ? '#b45309' : '#1d8fd1', 'stroke-width': wall.thickness, opacity: 0.7 }));
    }
  }
  for (const line of result.lines)
    svgEl.append(el('polyline', { ...stroke, points: line.points.map(flip).join(' '), stroke: '#8a95a3', 'data-id': line.id }));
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
  for (const text of [`Walls ${report.walls}`, `Doors ${report.doors}`, `Windows ${report.windows}`,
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
  for (const [kind, title] of [['walls', 'Walls'], ['doors', 'Doors'], ['windows', 'Windows']]) {
    const set = html('fieldset', undefined, div);
    html('legend', title, set);
    for (const group of groups) {
      const label = html('label', undefined, set);
      const input = html('input', undefined, label);
      Object.assign(input, { type: 'checkbox', value: group, checked: guess[kind].includes(group) });
      input.dataset.kind = kind;
      label.append(' ' + group);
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
  const data = await call('/api/jobs', { method: 'POST', body });
  if (!data) return;
  job = data;
  area = null;
  $('#clear-area').hidden = true;
  layerPickers(data.groups, data.guess);
  const units = $('#units');
  units.value = [...units.options].find((o) => Math.abs(Number(o.value) - data.units_per_metre) < 1e-6)?.value ?? '';
  $('#setup').hidden = false;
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
    body: JSON.stringify({ layers: { walls: chosen('walls'), doors: chosen('doors'), windows: chosen('windows'), area },
      units_per_metre: units, heights }),
  });
  if (!data) return;
  fit(data.lines);
  renderCheck(svg, data);
  renderView($('#view'), data);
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
  if (!box) return;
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
