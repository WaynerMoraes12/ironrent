/** Documentos e chaves PIX do Brasil, com as mesmas regras da API (backend/app/br.py). */

export const onlyDigits = (s: string) => s.replace(/\D/g, '');

function checkDigits(digits: number[], weights: number[]) {
  const sum = digits.reduce((acc, d, i) => acc + d * weights[i], 0);
  const r = sum % 11;
  return r < 2 ? 0 : 11 - r;
}

export function validCpf(text: string): boolean {
  const s = onlyDigits(text);
  if (s.length !== 11 || /^(\d)\1+$/.test(s)) return false;
  const d = [...s].map(Number);
  const d1 = checkDigits(d.slice(0, 9), [10, 9, 8, 7, 6, 5, 4, 3, 2]);
  const d2 = checkDigits(d.slice(0, 10), [11, 10, 9, 8, 7, 6, 5, 4, 3, 2]);
  return d[9] === d1 && d[10] === d2;
}

export function validCnpj(text: string): boolean {
  const s = onlyDigits(text);
  if (s.length !== 14 || /^(\d)\1+$/.test(s)) return false;
  const d = [...s].map(Number);
  const d1 = checkDigits(d.slice(0, 12), [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]);
  const d2 = checkDigits(d.slice(0, 13), [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]);
  return d[12] === d1 && d[13] === d2;
}

export const validCpfCnpj = (text: string) => validCpf(text) || validCnpj(text);

/** 529.982.247-25 ou 11.222.333/0001-81, conforme a quantidade de dígitos (formata enquanto digita). */
export function formatCpfCnpj(text: string): string {
  const s = onlyDigits(text).slice(0, 14);
  if (s.length <= 11) {
    return s.replace(/^(\d{3})(\d)/, '$1.$2').replace(/^(\d{3})\.(\d{3})(\d)/, '$1.$2.$3').replace(/\.(\d{3})(\d{1,2})$/, '.$1-$2');
  }
  return s
    .replace(/^(\d{2})(\d)/, '$1.$2')
    .replace(/^(\d{2})\.(\d{3})(\d)/, '$1.$2.$3')
    .replace(/\.(\d{3})(\d)/, '.$1/$2')
    .replace(/(\d{4})(\d{1,2})$/, '$1-$2');
}

export type PixKind = 'CPF' | 'CNPJ' | 'EMAIL' | 'PHONE' | 'EVP';

export const PIX_KINDS: { value: PixKind; label: string }[] = [
  { value: 'CPF', label: 'CPF' },
  { value: 'CNPJ', label: 'CNPJ' },
  { value: 'EMAIL', label: 'E-mail' },
  { value: 'PHONE', label: 'Celular' },
  { value: 'EVP', label: 'Chave aleatória' },
];

/** Telefone brasileiro com DDD → +55DDNNNNNNNN(N), ou null. */
export function normalizePhone(text: string): string | null {
  const raw = text.trim();
  let d = onlyDigits(raw);
  if (raw.startsWith('+')) {
    if (!d.startsWith('55')) return null;
    d = d.slice(2);
  } else if ((d.length === 12 || d.length === 13) && d.startsWith('55')) {
    d = d.slice(2);
  }
  if (![10, 11].includes(d.length) || d[0] === '0' || d[1] === '0') return null;
  if (d.length === 11 && d[2] !== '9') return null;
  return `+55${d}`;
}

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const EVP = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function normalizePix(key: string, kind: PixKind): { key: string; error: string | null } {
  const k = key.trim();
  const bad = (error: string) => ({ key: k, error });
  switch (kind) {
    case 'CPF':
      return validCpf(k) ? { key: onlyDigits(k), error: null } : bad('CPF inválido.');
    case 'CNPJ':
      return validCnpj(k) ? { key: onlyDigits(k), error: null } : bad('CNPJ inválido.');
    case 'EMAIL':
      return k.length <= 77 && EMAIL.test(k) ? { key: k.toLowerCase(), error: null } : bad('E-mail inválido.');
    case 'PHONE': {
      const p = normalizePhone(k);
      return p ? { key: p, error: null } : bad('Use um celular do Brasil, com DDD.');
    }
    case 'EVP':
      return EVP.test(k) ? { key: k.toLowerCase(), error: null } : bad('A chave aleatória tem 32 letras e números, com hífens.');
  }
}
