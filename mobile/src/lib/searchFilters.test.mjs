import assert from 'node:assert/strict';
import { test } from 'node:test';

import { orderNote, PRICE_CAPS } from './searchFilters.ts';

test('a frase da ordem acompanha a escolha', () => {
  assert.equal(orderNote(null, 'Campinas/SP'), 'Da mais perto para a mais longe de Campinas/SP, até 300 km.');
  assert.equal(orderNote(null, null), 'Sem localização: todas as máquinas, em ordem alfabética.');
  assert.equal(orderNote('preco', 'Campinas/SP'), 'Da menor para a maior diária, até 300 km de Campinas/SP.');
  assert.equal(orderNote('avaliacao', null), 'Das mais bem avaliadas para as que ainda não têm nota.');
});

test('faixas de diária em centavos, da menor para a maior', () => {
  const values = PRICE_CAPS.map((c) => c.cents);
  assert.deepEqual(values, [...values].sort((a, b) => a - b));
  assert.equal(PRICE_CAPS[0].label, 'Até R$ 500');
});
