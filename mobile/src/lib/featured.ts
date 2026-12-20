/** Máquinas da vitrine da página inicial. */
type Machine = { category: string; daily_rate_cents: number; photos: unknown[] };

/**
 * Até `limit` máquinas: com foto antes das sem foto, uma de cada tipo antes de repetir tipo,
 * e, dentro disso, as de diária maior primeiro (as máquinas grandes chamam a atenção).
 */
export function featuredMachines<T extends Machine>(list: T[], limit: number): T[] {
  const sorted = [...list].sort((a, b) => Number(b.photos.length > 0) - Number(a.photos.length > 0) || b.daily_rate_cents - a.daily_rate_cents);
  const seen = new Set<string>();
  const first: T[] = [];
  const rest: T[] = [];
  for (const m of sorted) {
    if (m.photos.length && !seen.has(m.category)) {
      seen.add(m.category);
      first.push(m);
    } else rest.push(m);
  }
  return [...first, ...rest].slice(0, limit); // `rest` já está na ordem de `sorted`
}
