// Furniture placement rules: node --test tests/layout.test.js
const test = require('node:test');
const assert = require('node:assert');
const load = () => import('../floorlab3d/static/layout.js');
const box = (w, d) => [[0, 0], [w, 0], [w, d], [0, d]];
const room = (use, w, d, name = '101') => ({ name, use, polygon: box(w, d) });
const kinds = (items) => [...new Set(items.map((i) => i.type))].sort();

test('furniture follows the room use or name', async () => {
  const { furnish } = await load();
  assert(kinds(furnish(room('Staff Office', 4, 4), [])).includes('desk'));
  assert(kinds(furnish(room("Men's Restroom", 4, 3), [])).includes('toilet'));
  assert(kinds(furnish(room('', 4, 4, 'Bedroom 1'), [])).includes('bed'));
  assert(kinds(furnish(room('Classroom', 9, 8), [])).filter((k) => k === 'desk').length === 1);
  assert(furnish(room('Classroom', 9, 8), []).filter((i) => i.type === 'desk').length >= 9);
  assert(kinds(furnish(room('Mechanical', 5, 5), [])).includes('rack'));
  for (const use of ['Elevator', 'Corridor', 'Stairway', 'Something else']) assert.deepStrictEqual(furnish(room(use, 3, 6), []), []);
});

test('everything stays inside the room, also when the building is rotated', async () => {
  const { furnish, corners, inside } = await load();
  const turn = ([x, y]) => [x * Math.cos(0.23) - y * Math.sin(0.23), x * Math.sin(0.23) + y * Math.cos(0.23)];
  const shapes = [box(4, 4), box(9, 8).map(turn), [[0, 0], [8, 0], [8, 3], [3, 3], [3, 7], [0, 7]].map(turn)];
  for (const polygon of shapes) for (const use of ['Office', 'Classroom', 'Restroom', 'Conference', 'Lounge', 'Storage', 'Laboratory', 'Kitchen']) {
    for (const item of furnish({ name: '1', use, polygon }, [])) {
      for (const c of corners(item)) assert(inside(c, polygon), `${use}: ${item.type} leaves the room`);
    }
  }
});

test('nothing is placed in front of a door, and tiny rooms stay empty', async () => {
  const { furnish, corners } = await load();
  const door = { x: 0, y: 2, width: 0.9 };
  for (const use of ['Office', 'Storage', 'Restroom', 'Classroom']) {
    for (const item of furnish(room(use, 4, 4), [door])) {
      for (const [x, y] of corners(item)) assert(Math.hypot(x - door.x, y - door.y) > door.width, `${use}: ${item.type} blocks the door`);
    }
  }
  assert.deepStrictEqual(furnish(room('Office', 0.8, 0.8), []), []);
});

test('a small office still gets a desk', async () => {
  const { furnish } = await load();
  for (const [w, d, door] of [[2.4, 4, { x: 1.2, y: 0, width: 0.9 }], [3.5, 2.6, { x: 0, y: 1.3, width: 0.9 }]]) {
    assert(furnish(room('Staff Office', w, d), [door]).some((i) => i.type === 'desk'), `${w} by ${d}`);
  }
});

test('a misread, very wide opening does not empty the whole room', async () => {
  const { furnish } = await load();
  assert(furnish(room('Office', 5, 5), [{ x: 0, y: 2.5, width: 14.8 }]).some((i) => i.type === 'desk'));
});
