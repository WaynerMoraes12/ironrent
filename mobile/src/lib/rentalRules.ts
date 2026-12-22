// Regras da locação mostradas antes de o cliente agir. Espelham o servidor (services/cancellation.py e
// services/hours.py); quem decide o valor é sempre o servidor.

type BookingLike = { start_date: string; end_date: string; daily_rate_cents: number; units: number; subtotal_cents: number };

const FREE_DAYS = 7; // a partir de 7 dias antes: devolve tudo
const LATE_DAYS = 2; // de 2 a 6 dias antes: fica metade; menos que isso, fica tudo
const CAP_DAYS = 7; // nunca mais que uma semana de diárias

const dayNumber = (iso: string) => Math.round(Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / 86_400_000);

export type CancelTier = 'gratis' | 'metade' | 'tudo';

export function cancelPreview(b: BookingLike, today: string): { tier: CancelTier; fee: number; refund: number } {
  const ahead = dayNumber(b.start_date) - dayNumber(today);
  const days = dayNumber(b.end_date) - dayNumber(b.start_date) + 1;
  const cap = b.daily_rate_cents * Math.min(days, CAP_DAYS) * b.units;
  const tier: CancelTier = ahead >= FREE_DAYS ? 'gratis' : ahead >= LATE_DAYS ? 'metade' : 'tudo';
  const raw = tier === 'gratis' ? 0 : tier === 'metade' ? Math.floor((b.subtotal_cents * 5000 + 5000) / 10000) : b.subtotal_cents;
  const fee = Math.min(raw, cap);
  return { tier, fee, refund: b.subtotal_cents - fee };
}

export function extensionPrice(b: BookingLike, newEnd: string): number {
  const days = dayNumber(newEnd) - dayNumber(b.end_date);
  return days > 0 ? days * b.daily_rate_cents * b.units : 0;
}

/** "1.234,5" → 1234.5. Com vírgula, ponto é milhar. Sem vírgula, ponto seguido de três dígitos também é
 *  milhar ("1.540" = 1540); senão é decimal ("12.5"). Vazio ou inválido → null. */
export function parseHours(text: string): number | null {
  const t = text.trim().replace(/\s/g, '');
  if (!t) return null;
  const thousands = t.includes(',') || /^\d{1,3}(\.\d{3})+$/.test(t);
  const normalized = thousands ? t.replace(/\./g, '').replace(',', '.') : t;
  if (!/^\d+(\.\d+)?$/.test(normalized)) return null;
  return Number(normalized);
}

export const formatHours = (h: number) => `${h.toLocaleString('pt-BR', { maximumFractionDigits: 1 })} h`;

type MeterLike = { start_date: string; meter_start: number | null; hours_per_day: number; extra_hour_cents: number };

/** Prévia da devolução com horímetro. Mesmas regras do servidor: franquia = dias com a máquina × horas por diária. */
export function hourExcess(b: MeterLike, meterEnd: number, returned: string) {
  const start = b.meter_start ?? 0;
  const days = dayNumber(returned) - dayNumber(b.start_date) + 1;
  const usedTenths = Math.round(meterEnd * 10) - Math.round(start * 10);
  const allowanceTenths = days * b.hours_per_day * 10;
  const extraTenths = Math.max(0, usedTenths - allowanceTenths);
  const problem =
    usedTenths < 0
      ? 'O horímetro da devolução não pode ser menor que o da retirada.'
      : usedTenths > days * 240
        ? `São mais horas do que ${days} dia(s) têm. Confira a leitura.`
        : null;
  return {
    used: usedTenths / 10,
    allowance: allowanceTenths / 10,
    extra: extraTenths / 10,
    cents: Math.ceil((extraTenths * b.extra_hour_cents) / 10),
    problem,
  };
}
