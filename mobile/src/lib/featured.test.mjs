import assert from 'node:assert/strict';
import { test } from 'node:test';

import { featuredMachines } from './featured.ts';

const m = (id, category, daily, photos = 1) => ({ id, category, daily_rate_cents: daily, photos: Array(photos).fill({}) });

test('uma máquina por tipo, a de diária maior primeiro', () => {
  const list = [m(1, 'Betoneira', 9000), m(2, 'Escavadeira', 190000), m(3, 'Escavadeira', 260000), m(4, 'Trator de esteira', 420000)];
  assert.deepEqual(featuredMachines(list, 8).map((x) => x.id), [4, 3, 1, 2]); // a segunda escavadeira só entra depois de um de cada tipo
});

test('máquina com foto vem antes de máquina sem foto', () => {
  const list = [m(1, 'Gerador', 500000, 0), m(2, 'Betoneira', 9000)];
  assert.deepEqual(featuredMachines(list, 8).map((x) => x.id), [2, 1]);
});

test('respeita o limite', () => {
  const list = [m(1, 'A', 3), m(2, 'B', 2), m(3, 'C', 1)];
  assert.deepEqual(featuredMachines(list, 2).map((x) => x.id), [1, 2]);
});
