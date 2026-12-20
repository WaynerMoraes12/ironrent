import assert from 'node:assert/strict';
import { test } from 'node:test';

import { DEFAULT_TIERS, simulate, tierFor } from './simulator.ts';

// Valores tirados do motor (backend: engine.quote + verification.classify).
const CASES = [
  [15_000_000, 45_000, 1, 'PEQUENO', 2100, 45_000, 9_450, 35_550],
  [15_000_001, 120_000, 7, 'MEDIO', 1850, 840_000, 155_400, 684_600],
  [60_000_000, 99_999, 3, 'MEDIO', 1850, 299_997, 55_499, 244_498],
  [60_000_001, 350_000, 30, 'GRANDE', 1600, 10_500_000, 1_680_000, 8_820_000],
  [8_000_000, 33_333, 5, 'PEQUENO', 2100, 166_665, 35_000, 131_665],
];

test('o repasse do simulador bate com o motor, nas faixas 2100/1850/1600', () => {
  for (const [declared, rate, days, tier, bps, subtotal, fee, payout] of CASES) {
    const r = simulate({ declaredValueCents: declared, dailyRateCents: rate, days }, DEFAULT_TIERS);
    assert.deepEqual(r, { tier, feeBps: bps, subtotalCents: subtotal, feeCents: fee, payoutCents: payout }, `${declared}`);
  }
});

test('o limite da faixa pertence à faixa de baixo', () => {
  assert.equal(tierFor(15_000_000, DEFAULT_TIERS).name, 'PEQUENO');
  assert.equal(tierFor(15_000_001, DEFAULT_TIERS).name, 'MEDIO');
});

test('valores fora do razoável não quebram a conta', () => {
  assert.equal(simulate({ declaredValueCents: 0, dailyRateCents: 0, days: 0 }, DEFAULT_TIERS).payoutCents, 0);
  assert.equal(simulate({ declaredValueCents: 1, dailyRateCents: 100, days: -3 }, DEFAULT_TIERS).payoutCents, 0);
});
