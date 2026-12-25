// Cutting the house open: node --test tests/stack.test.js
const test = require('node:test');
const assert = require('node:assert');
const load = () => import('../floorlab3d/static/stack.js');
const square = [[0, 0], [4, 0], [4, 4], [0, 4]];

test('a shape is cut at the section line, keeping the far side', async () => {
  const { cutAway } = await load();
  assert.deepStrictEqual(cutAway(square, -1), square);
  assert.deepStrictEqual(cutAway(square, 5), []);
  const half = cutAway(square, 3);
  assert.strictEqual(Math.min(...half.map((p) => p[1])), 3);
  assert.strictEqual(half.length, 4);
});

test('floors stack by storey, and spread apart when asked', async () => {
  const { floorHeights } = await load();
  assert.deepStrictEqual(floorHeights([{ level: 0 }, { level: 1 }, { level: 3 }], 2.7, 0), [0, 2.9, 5.8]);
  assert.deepStrictEqual(floorHeights([{ level: 0 }, { level: 1 }], 2.7, 2), [0, 4.9]);
});
