// The 3D view. z is up here; the exported file is turned to glTF's y-up.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFExporter } from 'three/addons/exporters/GLTFExporter.js';

const $ = (s) => document.querySelector(s);
let renderer, scene, camera, controls, model = null, data = null, bounds = null;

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
  scene.background = new THREE.Color('#f4f6f9');
  scene.add(new THREE.HemisphereLight('#ffffff', '#8a8578', 2.2));
  const sun = new THREE.DirectionalLight('#ffffff', 1.1);
  sun.position.set(5, -8, 12);
  scene.add(sun);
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

function place(top) {
  if (!bounds) return;
  const [cx, cy, span] = bounds;
  const size = span / Math.min(1, camera.aspect);   // back off when the pane is narrow
  controls.target.set(cx, cy, 0);
  if (top) camera.position.set(cx, cy - size * 0.001, size * 1.6);
  else camera.position.set(cx - size * 0.55, cy - size * 0.95, size * 0.95);
  controls.update();
  draw();
}

export function renderView(container, result) {
  if (!renderer) start(container);
  if (model) scene.remove(model);
  model = null;
  data = result;
  $('#labels').replaceChildren();
  $('#info').hidden = true;
  $('#export').disabled = !result;
  if (!result) { draw(); return; }
  model = new THREE.Group();
  const materials = {
    wall: new THREE.MeshStandardMaterial({ color: '#e7e2d7' }),
    glass: new THREE.MeshStandardMaterial({ color: '#7fc0e8', transparent: true, opacity: 0.45 }),
  };
  const shape = (points) => new THREE.Shape(points.map(([x, y]) => new THREE.Vector2(x, y)));
  const walls = new Map(result.building.walls.map((w) => [w.id, w]));
  for (const box of result.boxes) {
    const mesh = new THREE.Mesh(new THREE.ExtrudeGeometry(shape(box.footprint),
      { depth: box.z1 - box.z0, bevelEnabled: false }), materials[box.kind]);
    mesh.position.z = box.z0;
    mesh.userData.box = box;
    const w = walls.get(box.wall_id);
    const length = w.path.slice(1).reduce((s, p, i) => s + Math.hypot(p[0] - w.path[i][0], p[1] - w.path[i][1]), 0);
    mesh.userData.text = `Wall: ${length.toFixed(2)} m long, ${Math.round(w.thickness * 1000)} mm thick`;
    model.add(mesh);
  }
  const floorMaterial = new THREE.MeshBasicMaterial({ color: '#dfe8f2', side: THREE.DoubleSide });
  for (const room of result.building.rooms) {
    const floor = new THREE.Mesh(new THREE.ShapeGeometry(shape(room.polygon)), floorMaterial);
    floor.userData.text = roomText(room);
    model.add(floor);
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
  const geometry = new THREE.BufferGeometry().setFromPoints(points.map(([x, y]) => new THREE.Vector3(x, y, 0.004)));
  model.add(new THREE.LineSegments(geometry, new THREE.LineBasicMaterial({ color: '#5b6b7c' })));
  scene.add(model);
  const extent = new THREE.Box3().setFromObject(model);
  const centre = extent.getCenter(new THREE.Vector3()), size = extent.getSize(new THREE.Vector3());
  bounds = [centre.x, centre.y, Math.max(size.x, size.y, 4)];
  const tallest = Math.max(...result.boxes.map((b) => b.z1), 0.3);
  const cut = Math.min(1.6, tallest);   // open at the top so the inside is visible
  Object.assign($('#cut'), { max: tallest.toFixed(1), value: cut.toFixed(1) });
  applyCut(cut);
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
  for (const mesh of model.children) if (mesh.isMesh) {
    const copy = mesh.clone();
    copy.visible = true;     // the file holds full-height walls, whatever the cut
    copy.scale.z = 1;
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
