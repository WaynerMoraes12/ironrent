import assert from 'node:assert/strict';
import { test } from 'node:test';

import { checkReturnDate } from './returns.ts';

const B = { start_date: '2027-03-10', end_date: '2027-03-12' };

test('devolução no prazo não tem extras nem reembolso', () => {
  assert.deepEqual(checkReturnDate(B, '2027-03-12', '2027-03-20'), { error: null, extraDays: 0, unusedDays: 0 });
});

test('qualquer dia de atraso até hoje vira diária extra', () => {
  assert.deepEqual(checkReturnDate(B, '2027-03-15', '2027-03-20'), { error: null, extraDays: 3, unusedDays: 0 });
});

test('devolução antecipada devolve os dias não usados', () => {
  assert.deepEqual(checkReturnDate(B, '2027-03-10', '2027-03-11'), { error: null, extraDays: 0, unusedDays: 2 });
});

test('data no futuro ou antes da retirada é recusada', () => {
  assert.match(checkReturnDate(B, '2027-03-21', '2027-03-20').error ?? '', /futuro/);
  assert.match(checkReturnDate(B, '2027-03-09', '2027-03-20').error ?? '', /retirada/);
  assert.match(checkReturnDate(B, null, '2027-03-20').error ?? '', /DD\/MM\/AAAA/);
});
