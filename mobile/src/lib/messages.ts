/** Textos das mensagens da locação (sem React, para testar com node --test). */

const MONTHS = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
const BR_OFFSET_MS = 3 * 3600 * 1000; // Brasília, sem horário de verão desde 2019

/** Data e hora "de parede" em Brasília, lidas pelos getters UTC. */
const br = (d: Date) => new Date(d.getTime() - BR_OFFSET_MS);
const dayKey = (d: Date) => `${d.getUTCFullYear()}-${d.getUTCMonth()}-${d.getUTCDate()}`;
const two = (n: number) => String(n).padStart(2, '0');

/** "hoje, 12:32", "ontem, 09:05" ou "2 mar, 08:00". */
export function messageTime(iso: string, now: Date = new Date()): string {
  const t = br(new Date(iso));
  const today = br(now);
  const yesterday = new Date(today.getTime() - 86_400_000);
  const hour = `${two(t.getUTCHours())}:${two(t.getUTCMinutes())}`;
  if (dayKey(t) === dayKey(today)) return `hoje, ${hour}`;
  if (dayKey(t) === dayKey(yesterday)) return `ontem, ${hour}`;
  return `${t.getUTCDate()} ${MONTHS[t.getUTCMonth()]}, ${hour}`;
}

export const unreadLabel = (n: number) => (n > 0 ? `${n} ${n === 1 ? 'mensagem nova' : 'mensagens novas'}` : null);

const CLOSE_AFTER_DAYS = 30;

/** Mesma regra do servidor: expirada fecha já; cancelada ou concluída, 30 dias depois do último dia. */
export function threadClosed(
  b: { status: string; end_date: string; returned_date: string | null },
  todayISO: string,
): boolean {
  if (b.status === 'EXPIRADA') return true;
  if (b.status !== 'CANCELADA' && b.status !== 'CONCLUIDA') return false;
  const last = b.returned_date && b.returned_date > b.end_date ? b.returned_date : b.end_date;
  const limit = new Date(`${last}T00:00:00Z`);
  limit.setUTCDate(limit.getUTCDate() + CLOSE_AFTER_DAYS);
  return todayISO > limit.toISOString().slice(0, 10);
}
