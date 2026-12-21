/** Textos e regras das avaliações (sem dependência de React, para testar com node --test). */

const one = (avg: number) => avg.toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });

/** "4,5 de 5, 2 avaliações" ou "Sem avaliações ainda". */
export function ratingText(avg: number | null, count: number): string {
  if (!count || avg === null) return 'Sem avaliações ainda';
  return `${one(avg)} de 5, ${count} ${count === 1 ? 'avaliação' : 'avaliações'}`;
}

/** "4,7 (3)" para a lista da busca; null quando não há nota. */
export function ratingShort(avg: number | null, count: number): string | null {
  if (!count || avg === null) return null;
  return `${one(avg)} (${count})`;
}

export const starsFor = (avg: number | null) => (avg === null ? 0 : Math.min(5, Math.max(0, Math.round(avg))));

/** O cliente ainda pode avaliar: não avaliou e o prazo (60 dias depois da devolução) não acabou. */
export function canReview(b: { review: unknown; review_until: string | null }, now: Date = new Date()): boolean {
  return !b.review && !!b.review_until && now.getTime() < new Date(b.review_until).getTime();
}

export const RATING_WORDS = ['', 'Muito ruim', 'Ruim', 'Regular', 'Boa', 'Excelente'] as const;
