/** Minúsculo e sem acento, para comparar textos ("São" == "sao"). */
export const normalize = (s: string) =>
  s
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();

type Place = { name: string; uf: string };

/** Acha a cidade digitada: "Nome/UF", ou só o nome quando nenhuma outra cidade da lista tem o mesmo nome. */
export function findCity<C extends Place>(cities: C[], text: string): C | undefined {
  const t = normalize(text);
  if (!t) return undefined;
  const exact = cities.find((c) => normalize(`${c.name}/${c.uf}`) === t);
  if (exact) return exact;
  const byName = cities.filter((c) => normalize(c.name) === t);
  return byName.length === 1 ? byName[0] : undefined;
}
