/** Filtros e ordem da busca (sem React, para testar com node --test). */

export type SearchSort = 'preco' | 'avaliacao' | null;

export const PRICE_CAPS = [
  { cents: 50_000, label: 'Até R$ 500' },
  { cents: 100_000, label: 'Até R$ 1.000' },
  { cents: 200_000, label: 'Até R$ 2.000' },
  { cents: 400_000, label: 'Até R$ 4.000' },
] as const;

/** Explica, em uma frase, em que ordem a lista está. */
export function orderNote(sort: SearchSort, place: string | null): string {
  if (sort === 'preco') return place ? `Da menor para a maior diária, até 300 km de ${place}.` : 'Da menor para a maior diária.';
  if (sort === 'avaliacao')
    return place
      ? `Das mais bem avaliadas para as que ainda não têm nota, até 300 km de ${place}.`
      : 'Das mais bem avaliadas para as que ainda não têm nota.';
  return place ? `Da mais perto para a mais longe de ${place}, até 300 km.` : 'Sem localização: todas as máquinas, em ordem alfabética.';
}
