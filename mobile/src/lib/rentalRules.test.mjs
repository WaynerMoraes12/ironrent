// Regras da locação calculadas no app para mostrar antes de o cliente agir (o servidor decide de verdade).
import assert from 'node:assert/strict';
import { test } from 'node:test';

import { cancelPreview, extensionPrice, formatHours, hourExcess, parseHours } from './rentalRules.ts';

const booking = { start_date: '2027-03-10', end_date: '2027-03-12', daily_rate_cents: 100_000, units: 1, subtotal_cents: 300_000 };

test('cancelar com 7 dias ou mais não custa nada', () => {
  assert.deepEqual(cancelPreview(booking, '2027-03-03'), { tier: 'gratis', fee: 0, refund: 300_000 });
});

test('entre 7 e 2 dias fica metade', () => {
  assert.deepEqual(cancelPreview(booking, '2027-03-08'), { tier: 'metade', fee: 150_000, refund: 150_000 });
});

test('na véspera fica tudo, até uma semana de diárias', () => {
  assert.deepEqual(cancelPreview(booking, '2027-03-09'), { tier: 'tudo', fee: 300_000, refund: 0 });
  const long = { ...booking, end_date: '2027-04-08', subtotal_cents: 3_000_000 };
  assert.equal(cancelPreview(long, '2027-03-09').fee, 700_000);
});

test('prorrogação cobra os dias novos na diária combinada', () => {
  assert.equal(extensionPrice({ ...booking, units: 2 }, '2027-03-15'), 600_000);
  assert.equal(extensionPrice(booking, '2027-03-12'), 0);
});

test('horímetro aceita vírgula, ponto de milhar e espaço', () => {
  assert.equal(parseHours('1.234,5'), 1234.5);
  assert.equal(parseHours(' 1020 '), 1020);
  assert.equal(parseHours('12.5'), 12.5);
  // "1.540" no Brasil é mil quinhentos e quarenta, não 1,54 h (achado testando a devolução no navegador)
  assert.equal(parseHours('1.540'), 1540);
  assert.equal(parseHours('12.540.000'), 12540000);
  assert.equal(parseHours(''), null);
  assert.equal(parseHours('abc'), null);
  assert.equal(parseHours('-3'), null);
});

test('horas aparecem no formato brasileiro', () => {
  assert.equal(formatHours(1234.5), '1.234,5 h');
  assert.equal(formatHours(6), '6 h');
});

test('horas além da franquia contam os dias que a máquina ficou com o cliente', () => {
  const b = { start_date: '2027-03-10', meter_start: 1000, hours_per_day: 8, extra_hour_cents: 20_000 };
  assert.deepEqual(hourExcess(b, 1030.5, '2027-03-12'), { used: 30.5, allowance: 24, extra: 6.5, cents: 130_000, problem: null });
  assert.equal(hourExcess(b, 1030, '2027-03-13').extra, 0); // atraso: 4 dias de franquia
  assert.match(hourExcess(b, 999, '2027-03-12').problem, /menor/);
  assert.match(hourExcess(b, 1080, '2027-03-12').problem, /leitura/);
});
