import type { BookingStatus, DamageStatus, EquipmentStatus, SizeClass } from '@/api/types';

const brl = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });

export const money = (cents: number) => brl.format(cents / 100);

/** Converte "1.234,56" / "420.000" / "1234.56" / "1234" em centavos (ponto + 3 dígitos = milhar). */
export function parseMoney(text: string): number | null {
  const clean = text.replace(/[^\d,.-]/g, '');
  if (!clean) return null;
  const normalized = clean.includes(',')
    ? clean.replace(/\./g, '').replace(',', '.')
    : /^\d{1,3}(\.\d{3})+$/.test(clean)
      ? clean.replace(/\./g, '')
      : clean;
  const value = Number(normalized);
  return Number.isFinite(value) && value > 0 ? Math.round(value * 100) : null;
}

/** Percentual de dano digitado ("12,5") em bps (1250); null se fora de (0, 100]. */
export function parsePct(text: string): number | null {
  const v = Number(text.replace(',', '.').replace('%', '').trim());
  return text.trim() !== '' && Number.isFinite(v) && v > 0 && v <= 100 ? Math.round(v * 100) : null;
}

export const pct = (bps: number) => `${(bps / 100).toLocaleString('pt-BR', { maximumFractionDigits: 2 })}%`;

export const km = (value: number | null) =>
  value === null ? null : value < 10 ? `${value.toLocaleString('pt-BR', { maximumFractionDigits: 1 })} km` : `${Math.round(value)} km`;

/** "a 35 km" na linha da cidade; perto demais vira "a menos de 1 km". */
export const distanceText = (value: number | null) => (value === null ? null : value < 1 ? 'a menos de 1 km' : `a ${km(value)}`);

const MONTHS = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
const WEEKDAYS = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb'];

export function parseISODate(iso: string) {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number);
  return new Date(y, m - 1, d);
}

export function toISODate(date: Date) {
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${date.getFullYear()}-${m}-${d}`;
}

/** "25/12/2026" → "2026-12-25"; null se a data não existir. */
export function parseBR(text: string): string | null {
  const m = text.trim().match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  if (!m) return null;
  const [d, mo, y] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const date = new Date(y, mo - 1, d);
  return date.getFullYear() === y && date.getMonth() === mo - 1 && date.getDate() === d ? toISODate(date) : null;
}

/** "2026-12-25" → "25/12/2026" */
export const toBR = (iso: string) => iso.slice(0, 10).split('-').reverse().join('/');

export const addDays = (iso: string, n: number) => {
  const d = parseISODate(iso);
  d.setDate(d.getDate() + n);
  return toISODate(d);
};

/** O dia de hoje em Brasília (o mesmo do servidor), mesmo com o aparelho em outro fuso. */
export const today = (now: Date = new Date()) => {
  try {
    const parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo', year: 'numeric', month: '2-digit', day: '2-digit' })
      .formatToParts(now)
      .reduce<Record<string, string>>((acc, p) => ({ ...acc, [p.type]: p.value }), {});
    if (parts.year && parts.month && parts.day) return `${parts.year}-${parts.month}-${parts.day}`;
  } catch {
    // motor sem fusos horários: cai no cálculo abaixo
  }
  return new Date(now.getTime() - 3 * 3600_000).toISOString().slice(0, 10); // Brasília não tem horário de verão desde 2019
};

export const shortDate = (iso: string) => {
  const d = parseISODate(iso);
  return `${d.getDate()} ${MONTHS[d.getMonth()]}`;
};

export const weekday = (iso: string) => WEEKDAYS[parseISODate(iso).getDay()];

export const dateRange = (start: string, end: string) => (start === end ? shortDate(start) : `${shortDate(start)} a ${shortDate(end)}`);

export const sizeLabel: Record<SizeClass, string> = { PEQUENO: 'Pequeno porte', MEDIO: 'Médio porte', GRANDE: 'Grande porte' };

export const equipmentStatusLabel: Record<EquipmentStatus, string> = {
  EM_ANALISE: 'Em análise',
  APROVADO: 'Publicado',
  REPROVADO: 'Reprovado',
};

export const equipmentTone = (s: EquipmentStatus) => (({ EM_ANALISE: 'warn', APROVADO: 'ok', REPROVADO: 'bad' }) as const)[s];

export const bookingStatusLabel: Record<BookingStatus, string> = {
  PRE_RESERVADA: 'Aguardando pagamento',
  PAGA: 'Paga, aguardando retirada',
  EM_ANDAMENTO: 'Em andamento',
  DEVOLVIDA: 'Devolvida, laudo de dano pendente',
  EM_DISPUTA: 'Em análise pela administração',
  CONCLUIDA: 'Concluída',
  CANCELADA: 'Cancelada',
  EXPIRADA: 'Pré-reserva expirada',
};

export const damageStatusLabel: Record<DamageStatus, string> = {
  NENHUM: 'Sem danos',
  PENDENTE: 'Aguardando resposta do cliente',
  ACEITO: 'Aceito pelo cliente',
  CONTESTADO: 'Contestado pelo cliente',
  DECIDIDO: 'Decidido pela administração',
};
