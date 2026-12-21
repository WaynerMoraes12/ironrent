/** Período da locação: contagem de diárias, validação da busca, etapas da reserva e linha do tempo. */

const DAY = 86_400_000;
export const MAX_SEARCH_DAYS = 90;

const utc = (iso: string) => {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number);
  return Date.UTC(y, m - 1, d);
};

/** Diárias cobradas: retirada e devolução contam (10 a 12 = 3). Zero se o período está invertido. */
export function periodDays(start: string, end: string): number {
  const n = Math.round((utc(end) - utc(start)) / DAY) + 1;
  return n > 0 ? n : 0;
}

/** O que falta para o período valer na busca; null = pode buscar (com ou sem datas). */
export function periodCheck(start: string | null, end: string | null, todayISO: string): string | null {
  if (!start && !end) return null;
  if (!end) return 'Escolha também a devolução.';
  if (!start) return 'Escolha também a retirada.';
  if (utc(start) < utc(todayISO)) return 'A retirada já passou.';
  if (utc(end) < utc(start)) return 'A devolução vem depois da retirada.';
  if (periodDays(start, end) > MAX_SEARCH_DAYS) return `Períodos de até ${MAX_SEARCH_DAYS} dias por busca.`;
  return null;
}

export const periodText = (start: string, end: string) => {
  const n = periodDays(start, end);
  return n === 1 ? '1 diária' : `${n} diárias`;
};

/** Chave do cabeçalho Idempotency-Key: uma por intenção do usuário (reservar, pagar, sacar). */
export function idempotencyKey(): string {
  const c = (globalThis as { crypto?: { randomUUID?: () => string } }).crypto;
  if (c?.randomUUID) return c.randomUUID();
  const part = () => Math.random().toString(36).slice(2, 10).padEnd(8, '0');
  return `${Date.now().toString(36)}-${part()}-${part()}-${part()}`;
}

export const BOOKING_STEPS = [
  { key: 'periodo', label: 'Período' },
  { key: 'revisao', label: 'Revisão e termo' },
  { key: 'pagamento', label: 'Pagamento' },
  { key: 'confirmada', label: 'Confirmada' },
] as const;
export type BookingStepKey = (typeof BOOKING_STEPS)[number]['key'];

type StepState = 'feita' | 'atual' | 'proxima';
const TIMELINE = ['Pré-reservada', 'Paga', 'Retirada', 'Devolvida', 'Concluída'] as const;
const POSITION: Record<string, number> = {
  PRE_RESERVADA: 0,
  PAGA: 1,
  EM_ANDAMENTO: 2,
  DEVOLVIDA: 3,
  EM_DISPUTA: 3,
  CONCLUIDA: 5, // tudo feito
};

/** Linha do tempo da locação; null para cancelada ou expirada (fora do caminho normal). */
export function bookingTimeline(status: string): { label: string; state: StepState }[] | null {
  const at = POSITION[status];
  if (at === undefined) return null;
  return TIMELINE.map((label, i) => ({ label, state: i < at ? 'feita' : i === at ? 'atual' : 'proxima' }));
}

/** O que impede o período na agenda da máquina; null = cabe. */
export function rangeProblem(days: { date: string; free_units: number }[], start: string, end: string, units: number): string | null {
  if (end < start) return 'A devolução vem depois da retirada.';
  const i = days.findIndex((d) => d.date === start);
  const j = days.findIndex((d) => d.date === end);
  if (i < 0 || j < 0) return 'A agenda mostra os próximos 90 dias. Escolha datas dentro dela.';
  const span = days.slice(i, j + 1);
  if (span.some((d) => d.free_units === 0)) return 'A máquina não está livre em todos os dias. Veja a agenda.';
  if (span.some((d) => d.free_units < units)) return `Não há ${units} unidades livres em todos os dias. Veja a agenda.`;
  return null;
}
