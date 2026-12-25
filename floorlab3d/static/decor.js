// What the furniture and floors look like. Simple shapes made here, so no model files are needed.
import * as THREE from 'three';

const material = (color, extra = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.8, ...extra });
const SHARED = {
  wood: material('#b98e62'), dark: material('#4a4d55'), white: material('#f2f2f0', { roughness: 0.4 }),
  fabric: material('#7d8a99'), linen: material('#eef0f4'), blanket: material('#8fa6bd'),
  metal: material('#9aa1a9', { metalness: 0.5, roughness: 0.4 }), leaf: material('#4f8a4a'), pot: material('#c9c4bb'),
};

// each part: material, width, depth, height, then centre x, y and the height of its underside
const PARTS = {
  desk: (w, d) => [['wood', w, d, 0.05, 0, 0, 0.7], ['dark', 0.05, d, 0.7, -w / 2 + 0.05, 0, 0], ['dark', 0.05, d, 0.7, w / 2 - 0.05, 0, 0],
    ['dark', 0.5, 0.04, 0.3, 0, d / 4, 0.82], ['dark', 0.1, 0.06, 0.08, 0, d / 4, 0.75]],
  chair: () => [['fabric', 0.45, 0.45, 0.08, 0, 0, 0.42], ['fabric', 0.45, 0.07, 0.45, 0, -0.2, 0.5], ['dark', 0.07, 0.07, 0.42, 0, 0, 0]],
  table: (w, d) => [['wood', w, d, 0.06, 0, 0, 0.7], ['dark', 0.09, d * 0.6, 0.7, -w / 2 + 0.25, 0, 0], ['dark', 0.09, d * 0.6, 0.7, w / 2 - 0.25, 0, 0]],
  bench: (w, d) => [['white', w, d, 0.06, 0, 0, 0.88], ['metal', w - 0.2, d - 0.15, 0.88, 0, 0, 0]],
  shelf: (w, d) => [['wood', w, d, 1.3, 0, 0, 0], ['dark', w - 0.08, 0.02, 0.04, 0, -d / 2, 0.45], ['dark', w - 0.08, 0.02, 0.04, 0, -d / 2, 0.88]],
  rack: (w, d) => [0.1, 0.6, 1.1].map((z) => ['metal', w, d, 0.04, 0, 0, z]).concat(
    [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([i, j]) => ['dark', 0.04, 0.04, 1.4, i * (w / 2 - 0.02), j * (d / 2 - 0.02), 0]),
    [['wood', w * 0.35, d * 0.7, 0.3, -w * 0.22, 0, 0.64], ['fabric', w * 0.3, d * 0.7, 0.25, w * 0.2, 0, 0.14]]),
  toilet: (w, d) => [['white', w, 0.18, 0.75, 0, d / 2 - 0.09, 0], ['white', w * 0.85, d - 0.2, 0.42, 0, -0.08, 0]],
  basin: (w, d) => [['wood', w, d, 0.8, 0, 0, 0], ['white', w, d, 0.08, 0, 0, 0.8], ['metal', 0.04, 0.15, 0.18, 0, d / 4, 0.88]],
  sofa: (w, d) => [['fabric', w, d, 0.4, 0, 0, 0], ['fabric', w, 0.2, 0.45, 0, d / 2 - 0.1, 0.4],
    ['fabric', 0.18, d, 0.22, -w / 2 + 0.09, 0, 0.4], ['fabric', 0.18, d, 0.22, w / 2 - 0.09, 0, 0.4]],
  armchair: (w, d) => PARTS.sofa(w, d),
  coffee: (w, d) => [['wood', w, d, 0.05, 0, 0, 0.35], ['dark', w - 0.2, d - 0.2, 0.35, 0, 0, 0]],
  bed: (w, d) => [['wood', w, d, 0.3, 0, 0, 0], ['linen', w - 0.08, d - 0.08, 0.2, 0, 0, 0.3], ['blanket', w - 0.04, d * 0.62, 0.05, 0, -d * 0.18, 0.49],
    ['white', w * 0.6, 0.35, 0.12, 0, d / 2 - 0.3, 0.5], ['wood', w, 0.1, 0.95, 0, d / 2 - 0.02, 0]],
  wardrobe: (w, d) => [['wood', w, d, 1.35, 0, 0, 0], ['dark', 0.02, 0.02, 1.15, 0, -d / 2, 0.1]],
  nightstand: (w, d) => [['wood', w, d, 0.5, 0, 0, 0]],
  counter: (w, d) => [['wood', w, d, 0.86, 0, 0, 0], ['dark', w, d + 0.02, 0.05, 0, 0, 0.86]],
};

function round(mat, radius, height, z, sides = 16) {
  const mesh = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius * 0.75, height, sides), SHARED[mat]);
  mesh.rotation.x = Math.PI / 2;
  mesh.position.z = z + height / 2;
  return mesh;
}

export function piece({ type, x, y, angle, w, d }) {
  const group = new THREE.Group();
  if (type === 'plant') {
    group.add(round('pot', 0.18, 0.35, 0));
    const leaves = new THREE.Mesh(new THREE.IcosahedronGeometry(0.28, 1), SHARED.leaf);
    leaves.position.z = 0.6;
    group.add(leaves);
  } else {
    for (const [mat, pw, pd, ph, px, py, z] of PARTS[type](w, d)) {
      const mesh = new THREE.Mesh(new THREE.BoxGeometry(pw, pd, ph), SHARED[mat]);
      mesh.position.set(px, py, z + ph / 2);
      group.add(mesh);
    }
  }
  group.position.set(x, y, 0);
  group.rotation.z = angle;
  group.traverse((o) => { o.castShadow = o.receiveShadow = true; });
  return group;
}

// floors: a painted square that repeats every `metres`
function painted(metres, paint) {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 256;
  const g = canvas.getContext('2d');
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  paint(g, random);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
  texture.repeat.set(1 / metres, 1 / metres);
  texture.anisotropy = 8;
  return new THREE.MeshStandardMaterial({ map: texture, roughness: 0.75, side: THREE.DoubleSide });
}
const planks = () => painted(1.6, (g, random) => {
  for (let row = 0; row < 8; row++) for (let x = -random() * 200; x < 256;) {
    const length = 120 + random() * 120, light = 62 + random() * 9;
    g.fillStyle = `hsl(31 42% ${light}%)`;
    g.fillRect(x, row * 32, length, 32);
    g.fillStyle = `hsl(31 35% ${light - 16}%)`;
    g.fillRect(x, row * 32, 1, 32);
    g.fillRect(x, row * 32, length, 1);
    x += length;
  }
});
const tiles = (base, joint, across) => painted(across * 0.45, (g, random) => {
  const size = 256 / across;
  for (let i = 0; i < across; i++) for (let j = 0; j < across; j++) {
    g.fillStyle = joint;
    g.fillRect(i * size, j * size, size, size);
    g.fillStyle = `hsl(${base[0]} ${base[1]}% ${base[2] + random() * 3}%)`;
    g.fillRect(i * size + 1, j * size + 1, size - 2, size - 2);
  }
});
const speckled = (hue, sat, light) => painted(1, (g, random) => {
  g.fillStyle = `hsl(${hue} ${sat}% ${light}%)`;
  g.fillRect(0, 0, 256, 256);
  for (let i = 0; i < 2500; i++) {
    g.fillStyle = `hsl(${hue} ${sat}% ${light - 8 + random() * 16}%)`;
    g.fillRect(random() * 256, random() * 256, 2, 2);
  }
});

let floors = null;
export function floorMaterial(kind) {
  floors ??= {
    wood: planks(), tile: tiles([200, 12, 82], '#aab4ba', 4), stone: tiles([36, 12, 76], '#b9b2a6', 2),
    carpet: speckled(215, 14, 68), concrete: speckled(40, 4, 70),
  };
  const name = { restroom: 'tile', kitchen: 'tile', storage: 'concrete', office: 'carpet', classroom: 'carpet', conference: 'carpet',
    lab: 'stone', lounge: 'wood', bedroom: 'wood', dining: 'wood' }[kind] ?? 'stone';
  return floors[name];
}
