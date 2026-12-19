/** Regras da data de devolução, iguais às da API (backend/app/services/booking.py). */

const dayNumber = (iso: string) => {
  const [y, m, d] = iso.split('-').map(Number);
  return Date.UTC(y, m - 1, d) / 86_400_000;
};

export interface ReturnCheck {
  error: string | null;
  /** dias depois da data combinada: cobrados do cliente (que pode contestar) */
  extraDays: number;
  /** dias antes da data combinada: devolvidos ao cliente */
  unusedDays: number;
}

/** returnedIso: a data digitada (null se inválida); todayIso: hoje no aparelho. */
export function checkReturnDate(
  b: { start_date: string; end_date: string },
  returnedIso: string | null,
  todayIso: string,
): ReturnCheck {
  if (!returnedIso) return { error: 'Use DD/MM/AAAA.', extraDays: 0, unusedDays: 0 };
  if (returnedIso < b.start_date) return { error: 'A devolução não pode ser antes da retirada.', extraDays: 0, unusedDays: 0 };
  if (returnedIso > todayIso) return { error: 'A devolução não pode estar no futuro.', extraDays: 0, unusedDays: 0 };
  const diff = dayNumber(returnedIso) - dayNumber(b.end_date);
  return { error: null, extraDays: Math.max(0, diff), unusedDays: Math.max(0, -diff) };
}
