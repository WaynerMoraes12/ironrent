import assert from 'node:assert/strict';
import { test } from 'node:test';

import { canReview, ratingShort, ratingText, starsFor } from './reviews.ts';

test('nota por extenso, com vírgula e plural', () => {
  assert.equal(ratingText(4.5, 2), '4,5 de 5, 2 avaliações');
  assert.equal(ratingText(5, 1), '5,0 de 5, 1 avaliação');
  assert.equal(ratingText(null, 0), 'Sem avaliações ainda');
});

test('nota curta para a lista da busca', () => {
  assert.equal(ratingShort(4.67, 3), '4,7 (3)');
  assert.equal(ratingShort(null, 0), null);
});

test('estrelas cheias arredondam a média', () => {
  assert.equal(starsFor(4.4), 4);
  assert.equal(starsFor(4.5), 5);
  assert.equal(starsFor(null), 0);
});

test('o cliente avalia só dentro do prazo e uma vez', () => {
  const now = new Date('2027-03-20T12:00:00Z');
  const base = { review: null, review_until: '2027-05-11T20:00:00Z' };
  assert.equal(canReview(base, now), true);
  assert.equal(canReview({ ...base, review: { id: 1 } }, now), false);
  assert.equal(canReview({ ...base, review_until: null }, now), false);
  assert.equal(canReview(base, new Date('2027-05-12T00:00:00Z')), false);
});

test('prazo da avaliação no dia de Brasília, não no do UTC', async () => {
  const { reviewDeadline } = await import('./reviews.ts');
  assert.equal(reviewDeadline('2027-05-12T01:30:00Z'), '11 mai'); // 22:30 do dia 11 em Brasília
  assert.equal(reviewDeadline('2027-05-11T20:00:00Z'), '11 mai');
});
