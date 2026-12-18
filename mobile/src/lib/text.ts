/** Minúsculo e sem acento, para comparar textos ("São" == "sao"). */
export const normalize = (s: string) =>
  s
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();
