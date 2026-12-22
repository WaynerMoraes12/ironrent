// Testes de funções puras do app. Rode com `npm test` (runner nativo do Node 24, que lê .ts).
import assert from 'node:assert/strict';
import { test } from 'node:test';

import { parseMoney } from './format.ts';

test('ponto como separador de milhar (pt-BR), sem vírgula', () => {
  // Achado da revisão final: "420.000" virava R$ 420,00 e derrubava a taxa e o valor de dano.
  assert.equal(parseMoney('420.000'), 42_000_000);
  assert.equal(parseMoney('1.350'), 135_000);
  assert.equal(parseMoney('1.200.000'), 120_000_000);
});

test('formatos já aceitos continuam iguais', () => {
  assert.equal(parseMoney('420.000,00'), 42_000_000);
  assert.equal(parseMoney('R$ 1.350,50'), 135_050);
  assert.equal(parseMoney('1350'), 135_000);
  assert.equal(parseMoney('12,5'), 1_250);
  assert.equal(parseMoney('12.5'), 1_250); // ponto com 1 ou 2 casas = decimal
  assert.equal(parseMoney('12.50'), 1_250);
});

test('entradas inválidas', () => {
  assert.equal(parseMoney(''), null);
  assert.equal(parseMoney('abc'), null);
  assert.equal(parseMoney('0'), null);
  assert.equal(parseMoney('-5'), null);
});

test('distância por extenso para a linha da cidade', async () => {
  const { distanceText } = await import('./format.ts');
  assert.equal(distanceText(0), 'a menos de 1 km');
  assert.equal(distanceText(0.4), 'a menos de 1 km');
  assert.equal(distanceText(3.25), 'a 3,3 km');
  assert.equal(distanceText(35.4), 'a 35 km');
  assert.equal(distanceText(null), null);
});

test('hoje é o dia em Brasília, como no servidor, qualquer que seja o fuso do aparelho', async () => {
  const { today } = await import('./format.ts');
  // 22h de 10/03 em Brasília já é 11/03 em UTC (e em Lisboa): a retirada de "hoje" continua sendo 10/03.
  assert.equal(today(new Date('2027-03-11T01:00:00Z')), '2027-03-10');
  assert.equal(today(new Date('2027-03-11T03:00:00Z')), '2027-03-11');
  assert.equal(today(new Date('2027-01-01T02:59:00Z')), '2026-12-31');
});
