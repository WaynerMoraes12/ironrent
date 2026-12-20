/** Simulador do locador: quanto ele recebe, com a mesma conta do motor (backend: engine.quote). */

export interface Tier {
  name: 'PEQUENO' | 'MEDIO' | 'GRANDE';
  /** teto do valor declarado da máquina, em centavos (null = sem teto) */
  max_value_cents: number | null;
  fee_bps: number;
}

/** As mesmas da API; o site troca pelas de GET /config quando elas chegam. */
export const DEFAULT_TIERS: Tier[] = [
  { name: 'PEQUENO', max_value_cents: 15_000_000, fee_bps: 2100 },
  { name: 'MEDIO', max_value_cents: 60_000_000, fee_bps: 1850 },
  { name: 'GRANDE', max_value_cents: null, fee_bps: 1600 },
];

export const TIER_LABEL: Record<Tier['name'], string> = { PEQUENO: 'Pequeno porte', MEDIO: 'Médio porte', GRANDE: 'Grande porte' };

/** Faixa pelo valor declarado; o limite pertence à faixa de baixo. */
export function tierFor(declaredValueCents: number, tiers: Tier[]): Tier {
  return tiers.find((t) => t.max_value_cents === null || declaredValueCents <= t.max_value_cents) ?? tiers[tiers.length - 1];
}

const applyBps = (amount: number, bps: number) => Math.floor((amount * bps + 5000) / 10000);

export function simulate(
  input: { declaredValueCents: number; dailyRateCents: number; days: number },
  tiers: Tier[],
): { tier: Tier['name']; feeBps: number; subtotalCents: number; feeCents: number; payoutCents: number } {
  const tier = tierFor(Math.max(0, input.declaredValueCents), tiers);
  const rate = Math.max(0, Math.round(input.dailyRateCents));
  const days = Math.max(0, Math.floor(input.days));
  const subtotal = rate * days;
  const fee = applyBps(subtotal, tier.fee_bps);
  return { tier: tier.name, feeBps: tier.fee_bps, subtotalCents: subtotal, feeCents: fee, payoutCents: subtotal - fee };
}
