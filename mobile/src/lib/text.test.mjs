import assert from 'node:assert/strict';
import { test } from 'node:test';

import { findCity } from './text.ts';

const cities = [
  { name: 'São Paulo', uf: 'SP', lat: -23.55, lon: -46.63 },
  { name: 'Manaus', uf: 'AM', lat: -3.1, lon: -60.02 },
  { name: 'Bom Jesus', uf: 'PI', lat: -9.07, lon: -44.36 },
  { name: 'Bom Jesus', uf: 'RS', lat: -28.67, lon: -50.43 },
];

test('acha a cidade por "nome/UF", sem acento e sem diferença de maiúscula', () => {
  assert.equal(findCity(cities, 'sao paulo/sp')?.uf, 'SP');
  assert.equal(findCity(cities, 'Bom Jesus/RS')?.lat, -28.67);
});

test('acha a cidade só pelo nome quando o nome é único', () => {
  assert.equal(findCity(cities, 'Manaus')?.uf, 'AM');
  assert.equal(findCity(cities, ' são paulo ')?.uf, 'SP');
});

test('não escolhe sozinho entre cidades de mesmo nome', () => {
  assert.equal(findCity(cities, 'Bom Jesus'), undefined);
});

test('cidade fora da lista não é achada', () => {
  assert.equal(findCity(cities, 'Recife'), undefined);
  assert.equal(findCity(cities, ''), undefined);
});
