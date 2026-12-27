import assert from 'node:assert/strict';
import test from 'node:test';
import { checkPractice, finalLineMatches, practiceExamples } from '../lib/practice.ts';
import { cubic, diagonal, boxView } from '../lib/interactive-math.ts';

const [positive, fraction, negative] = practiceExamples;
const grades = (draft, problem = positive) => checkPractice(draft, problem).map(row => row.status);

test('all three examples accept exact values and equivalent intermediate steps', () => {
  assert.deepEqual(grades('x+1=3\n2x=x+2\n2=x'), ['equivalent', 'equivalent', 'solved']);
  assert.deepEqual(grades('3x=2\nx=4/6', fraction), ['equivalent', 'solved']);
  assert.deepEqual(grades('−2x=6\n−3=x', negative), ['equivalent', 'solved']);
  assert.deepEqual(grades('0.666667', fraction), ['changed']);
  assert.deepEqual(grades('4/2'), ['solved']);
});

test('feedback stops at the first wrong or unsupported line', () => {
  assert.deepEqual(checkPractice('\n2x=4\n2x=10\nx=2', positive).map(({ line, status }) => [line, status]), [[2, 'equivalent'], [3, 'changed']]);
  for (const input of ['x=x', '1=0', 'x=3', '1/2']) assert.deepEqual(grades(input), ['changed'], input);
  for (const input of ['1/0', 'x/x=1', 'x²=4', 'x1=2', '2 3', 'x=>2', 'x=1=2', 'x+', 'x=2+']) assert.deepEqual(grades(input), ['unreadable'], input);
  assert.deepEqual(grades('x/2=1'), ['equivalent']);
  assert.deepEqual(grades('x=2/1'), ['solved']);
  assert.deepEqual(grades('2x/3=4/3'), ['equivalent']);
});

test('limits apply before grading an oversized or excessively long derivation', () => {
  assert.deepEqual(grades('x=' + '9'.repeat(180)), ['unreadable']);
  assert.equal(grades('2x=4\n'.repeat(12) + 'x=2').at(-1), 'unreadable');
});

test('a correct final substitution is distinct from a verified derivation', () => {
  const last = draft => finalLineMatches(draft, positive, checkPractice(draft, positive));
  assert.equal(last('2x=10\nx=2'), true);
  assert.equal(last('2x=4\n\n?\n2=x\n'), true);
  assert.equal(last('2x=10\nx=5'), false);
  assert.equal(last('2x=10\nx=2\n?'), false);
  assert.equal(last('2x=4\n'.repeat(12) + 'x=2'), false);
});

test('slope signs distinguish a stationary inflection from two extrema', () => {
  for (const a of [-2, -1, 0, 0.25, 1, 2]) {
    const f = cubic(a);
    assert.equal(f.stationary.length, a < 0 ? 0 : a === 0 ? 1 : 2);
    for (const x of f.stationary) assert.ok(Math.abs(f.slope(x)) < 1e-10);
    const boundaries = [-3, ...f.stationary, 3];
    assert.deepEqual(f.signs, boundaries.slice(1).map((x, i) => f.slope((x + boundaries[i]) / 2) > 0 ? '+' : '−'));
  }
  assert.equal(cubic(1).value(-1), 2);
  assert.equal(cubic(1).value(1), -2);
});

test('rotating the box leaves the three-dimensional diagonal and base unchanged', () => {
  const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  assert.deepEqual([1,2,3,4].map(h=>diagonal(h).ratio), ['1/3','1/√3','3/√17','2/√6']);
  assert.ok(Math.abs(diagonal(2).sine - 1 / Math.sqrt(3)) < 1e-12);
  assert.equal(diagonal(3).length, Math.sqrt(17));
  for (const h of [1, 2, 3, 4]) {
    const measurements = new Set();
    for (let angle = 0; angle < 360; angle += 15) {
      const points = boxView(h, angle);
      assert.ok(points.every(p => p.x > 15 && p.x < 525 && p.y > 20 && p.y < 390));
      assert.equal(points[2].x, points[6].x);
      assert.ok(Math.abs(distance(points[0], points[4]) - distance(points[2], points[6])) < 1e-9);
      measurements.add(distance(points[0], points[6]).toFixed(3));
    }
    assert.ok(measurements.size > 4);
    assert.ok(Math.abs(Math.sin(diagonal(h).angle * Math.PI / 180) - diagonal(h).sine) < 1e-12);
  }
});
