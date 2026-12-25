// The 3D view. z is up here; the exported file is turned to glTF's y-up.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js';
import { furnish, roomKind } from './layout.js';
import { floorMaterial, piece } from './decor.js';
import { savePicture } from './save.js';

const $ = (s) => document.querySelector(s);
let renderer, scene, camera, controls, sun, model = null, data = null, bounds = null;

// shorten walls to the cut height, so their tops stay solid
function applyCut(height) {
  for (const mesh of model?.children ?? []) {
    const box = mesh.userData.box;
    if (!box) continue;
    const shown = Math.min(box.z1, height) - box.z0;
    mesh.visible = shown > 0;
    mesh.scale.z = Math.max(shown, 0.001) / (box.z1 - box.z0);
  }
}

function start(container) {
  renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(window.devicePixelRatio);
  container.prepend(renderer.domElement);
  scene = new THREE.Scene();
  scene.background = new THREE.Color('#f7f8fa');
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  scene.add(new THREE.HemisphereLight('#ffffff', '#e4ded2', 2.5));
  const fill = new THREE.DirectionalLight('#eef3ff', 0.7);   // lifts the wall faces turned from the sun
  fill.position.set(-8, -5, 6);
  scene.add(fill);
  sun = new THREE.DirectionalLight('#fff4e2', 1.6);
  sun.castShadow = true;
  sun.shadow.mapSize.set(4096, 4096);
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.02;
  scene.add(sun, sun.target);
  camera = new THREE.PerspectiveCamera(40, 1, 0.1, 2000);
  camera.up.set(0, 0, 1);
  controls = new OrbitControls(camera, renderer.domElement);
  controls.addEventListener('change', draw);
  new ResizeObserver(() => {
    renderer.setSize(container.clientWidth, container.clientHeight, false);
    camera.aspect = container.clientWidth / Math.max(1, container.clientHeight);
    camera.updateProjectionMatrix();
    draw();
  }).observe(container);
  let down = null;
  renderer.domElement.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; });
  renderer.domElement.addEventListener('pointerup', (e) => {
    if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 4) pick(e);
  });
}

function draw() {
  if (!renderer) return;
  renderer.render(scene, camera);
  const { clientWidth: w, clientHeight: h } = renderer.domElement;
  for (const label of document.querySelectorAll('.room-label')) {
    const p = new THREE.Vector3(Number(label.dataset.x), Number(label.dataset.y), 0).project(camera);
    label.style.left = `${(p.x + 1) / 2 * w}px`;
    label.style.top = `${(1 - p.y) / 2 * h}px`;
  }
}

export function showRoomInfo(text) {
  $('#info').textContent = text;
  $('#info').hidden = false;
}

const roomText = (r) => `${r.name}${r.use ? `, ${r.use}` : ''}: ${r.area_m2.toFixed(2)} m²`;

function pick(event) {
  if (!model) return;
  const rect = renderer.domElement.getBoundingClientRect();
  const ray = new THREE.Raycaster();
  ray.setFromCamera(new THREE.Vector2((event.clientX - rect.left) / rect.width * 2 - 1,
    1 - (event.clientY - rect.top) / rect.height * 2), camera);
  const hit = ray.intersectObjects(model.children).find((h) => h.object.visible && h.object.userData.text);
  if (hit) showRoomInfo(hit.object.userData.text);
}

// look from one direction, at the distance where the whole model just fits the pane
function place(top) {
  if (!bounds) return;
  const { box } = bounds;
  const from = new THREE.Vector3(...(top ? [0, -0.001, 1] : [-0.4, -0.7, 0.8])).normalize();
  const target = box.getCenter(new THREE.Vector3());
  let distance = bounds.span * 2;
  const corners = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => new THREE.Vector3(
    i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z));
  for (let pass = 0; pass < 8; pass++) {
    camera.position.copy(target).addScaledVector(from, distance);
    camera.lookAt(target);
    camera.updateMatrixWorld();
    const seen = corners.map((c) => c.clone().project(camera));
    const xs = seen.map((p) => p.x), ys = seen.map((p) => p.y);
    // slide so the model sits in the middle, then move in or out; the buttons need the top strip
    const half = Math.tan(camera.fov * Math.PI / 360) * distance;
    target.addScaledVector(new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 0), (Math.min(...xs) + Math.max(...xs)) / 2 * half * camera.aspect);
    target.addScaledVector(new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 1), (Math.min(...ys) + Math.max(...ys)) / 2 * half);
    distance *= Math.max((Math.max(...xs) - Math.min(...xs)) / 1.9, (Math.max(...ys) - Math.min(...ys)) / 1.75);
  }
  camera.position.copy(target).addScaledVector(from, distance);
  controls.target.copy(target);
  controls.update();
  draw();
}

export function renderView(container, result) {
  if (!renderer) start(container);
  if (model) scene.remove(model);
  for (const id of ['#png', '#jpg', '#pdf']) $(id).disabled = !result;
  model = null;
  data = result;
  $('#labels').replaceChildren();
  $('#info').hidden = true;
  $('#export').disabled = !result;
  if (!result) { draw(); return; }
  model = new THREE.Group();
  const materials = {
    wall: new THREE.MeshStandardMaterial({ color: '#fbfaf8', roughness: 0.9 }),
    glass: new THREE.MeshStandardMaterial({ color: '#7fc0e8', transparent: true, opacity: 0.45 }),
  };
  const shape = (points) => new THREE.Shape(points.map(([x, y]) => new THREE.Vector2(x, y)));
  const walls = new Map(result.building.walls.map((w) => [w.id, w]));
  for (const box of result.boxes) {
    const mesh = new THREE.Mesh(new THREE.ExtrudeGeometry(shape(box.footprint),
      { depth: box.z1 - box.z0, bevelEnabled: false }), materials[box.kind]);
    mesh.position.z = box.z0;
    mesh.userData.box = box;
    mesh.receiveShadow = true;
    mesh.castShadow = box.kind === 'wall';
    const w = walls.get(box.wall_id);
    const length = w.path.slice(1).reduce((s, p, i) => s + Math.hypot(p[0] - w.path[i][0], p[1] - w.path[i][1]), 0);
    mesh.userData.text = `Wall: ${length.toFixed(2)} m long, ${Math.round(w.thickness * 1000)} mm thick`;
    model.add(mesh);
  }
  // where each door is, so furniture leaves it clear
  const doors = result.building.openings.filter((o) => o.kind === 'door').map((o) => {
    const [a, b] = walls.get(o.wall_id).path;
    const t = (o.offset + o.width / 2) / Math.hypot(b[0] - a[0], b[1] - a[1]);
    return { x: a[0] + (b[0] - a[0]) * t, y: a[1] + (b[1] - a[1]) * t, width: o.width };
  });
  for (const room of result.building.rooms) {
    const floor = new THREE.Mesh(new THREE.ShapeGeometry(shape(room.polygon)), floorMaterial(roomKind(room)));
    floor.receiveShadow = true;
    floor.userData.text = roomText(room);
    model.add(floor);
    for (const item of furnish(room, doors)) model.add(piece(item));
    const xs = room.polygon.map((p) => p[0]), ys = room.polygon.map((p) => p[1]);
    const label = document.createElement('button');
    label.className = 'room-label';
    label.textContent = room.name;
    label.dataset.x = (Math.min(...xs) + Math.max(...xs)) / 2;
    label.dataset.y = (Math.min(...ys) + Math.max(...ys)) / 2;
    label.onclick = () => showRoomInfo(roomText(room));
    $('#labels').append(label);
  }
  const k = result.kind === 'pdf' ? result.scale : 1;
  const points = result.lines.flatMap((l) => l.points.slice(1).flatMap((p, i) => [l.points[i], p]))
    .map(([x, y]) => [x / k, y / k]);
  // the drawing is kept a little way around the building; long grid lines would swamp the picture
  const reach = new THREE.Box2();
  for (const box of result.boxes) for (const [x, y] of box.footprint) reach.expandByPoint(new THREE.Vector2(x, y));
  reach.expandByScalar(3);
  const near = [];
  for (let i = 0; i < points.length; i += 2) {
    const ends = points.slice(i, i + 2);
    if (reach.isEmpty() || ends.every(([x, y]) => reach.containsPoint(new THREE.Vector2(x, y)))) near.push(...ends);
  }
  const geometry = new THREE.BufferGeometry().setFromPoints(near.map(([x, y]) => new THREE.Vector3(x, y, -0.02)));
  model.add(new THREE.LineSegments(geometry, new THREE.LineBasicMaterial({ color: '#9aa8b8' })));
  scene.add(model);
  const extent = new THREE.Box3().setFromObject(model);
  const centre = extent.getCenter(new THREE.Vector3()), size = extent.getSize(new THREE.Vector3());
  const span = Math.max(size.x, size.y, 4);
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(span * 3, span * 3), new THREE.ShadowMaterial({ opacity: 0.18 }));
  ground.position.set(centre.x, centre.y, -0.05);
  ground.receiveShadow = true;
  model.add(ground);
  sun.position.set(centre.x + span * 0.35, centre.y - span * 0.45, span * 0.7);
  sun.target.position.set(centre.x, centre.y, 0);
  Object.assign(sun.shadow.camera, { left: -span * 0.75, right: span * 0.75, top: span * 0.75, bottom: -span * 0.75, near: 0.1, far: span * 3 });
  sun.shadow.camera.updateProjectionMatrix();
  const tallest = Math.max(...result.boxes.map((b) => b.z1), 0.3);
  const cut = Math.min(1.6, tallest);   // open at the top so the inside is visible
  Object.assign($('#cut'), { max: tallest.toFixed(1), value: cut.toFixed(1) });
  applyCut(cut);
  // frame the walls, not the drawing lines around them
  const walled = new THREE.Box3();
  for (const mesh of model.children) if (mesh.userData.box) walled.expandByObject(mesh);
  bounds = { box: walled.isEmpty() ? extent : walled, span };
  place(false);
}

// names hide the model on large plans, so they are off until asked for
$('#show-labels').onchange = (e) => { $('#labels').hidden = !e.target.checked; draw(); };
$('#top').onclick = () => place(true);
$('#orbit').onclick = () => place(false);
$('#cut').oninput = (e) => { applyCut(Number(e.target.value)); draw(); };
$('#export').onclick = () => {
  const turned = new THREE.Group();
  turned.rotation.x = -Math.PI / 2;
  for (const part of model.children) if ((part.isMesh && !part.material.isShadowMaterial) || part.isGroup) {
    const copy = part.clone();
    copy.visible = true;     // the file holds full-height walls, whatever the cut
    if (part.userData.box) copy.scale.z = 1;
    turned.add(copy);
  }
  turned.updateMatrixWorld(true);
  new GLTFExporter().parse(turned, (buffer) => {
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([buffer], { type: 'model/gltf-binary' }));
    link.download = 'floorplan.glb';
    link.click();
    URL.revokeObjectURL(link.href);
  }, (error) => { $('#error').textContent = `Export failed: ${error.message}`; }, { binary: true });
};

// a sharper picture than the screen shows, from the same viewpoint
function snapshot() {
  const canvas = renderer.domElement, ratio = renderer.getPixelRatio();
  renderer.setPixelRatio(Math.min(3600 / canvas.clientWidth, 6));
  draw();
  const picture = document.createElement('canvas');
  [picture.width, picture.height] = [canvas.width, canvas.height];
  const g = picture.getContext('2d');
  g.drawImage(canvas, 0, 0);
  if (!$('#labels').hidden) {                  // names are on the page, not in the 3D canvas
    const k = canvas.width / canvas.clientWidth;
    g.font = `${13 * k}px sans-serif`;
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    for (const label of document.querySelectorAll('.room-label')) {
      const x = parseFloat(label.style.left) * k, y = parseFloat(label.style.top) * k;
      const width = g.measureText(label.textContent).width + 12 * k;
      g.fillStyle = "#ffffffdd";
      g.fillRect(x - width / 2, y - 10 * k, width, 20 * k);
      g.fillStyle = '#1d2733';
      g.fillText(label.textContent, x, y);
    }
  }
  renderer.setPixelRatio(ratio);
  draw();
  return trimmed(picture);
}

// cut away the empty margin, so the picture can go straight into a brochure
function trimmed(picture) {
  const { width: w, height: h } = picture;
  const d = picture.getContext('2d').getImageData(0, 0, w, h).data;
  let x0 = w, y0 = h, x1 = 0, y1 = 0;
  for (let y = 0; y < h; y += 2) for (let x = 0; x < w; x += 2) {
    const i = (y * w + x) * 4;
    if (Math.abs(d[i] - d[0]) + Math.abs(d[i + 1] - d[1]) + Math.abs(d[i + 2] - d[2]) > 8) {
      [x0, y0, x1, y1] = [Math.min(x0, x), Math.min(y0, y), Math.max(x1, x), Math.max(y1, y)];
    }
  }
  if (x1 <= x0 || y1 <= y0) return picture;
  const margin = Math.round(Math.max(x1 - x0, y1 - y0) * 0.04);
  [x0, y0] = [Math.max(x0 - margin, 0), Math.max(y0 - margin, 0)];
  [x1, y1] = [Math.min(x1 + margin, w), Math.min(y1 + margin, h)];
  const out = document.createElement('canvas');
  [out.width, out.height] = [x1 - x0, y1 - y0];
  out.getContext('2d').drawImage(picture, x0, y0, out.width, out.height, 0, 0, out.width, out.height);
  return out;
}
for (const format of ['png', 'jpg', 'pdf']) $(`#${format}`).onclick = () => savePicture(snapshot(), format);
