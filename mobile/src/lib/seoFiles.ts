/** sitemap.xml e robots.txt, gerados depois do build com o endereço do site (scripts/seo-files.mjs). */

export const PUBLIC_PAGES = ['/', '/buscar', '/como-funciona', '/anuncie', '/perguntas-frequentes', '/contato', '/termos', '/privacidade'];

const PRIVATE = ['/conta', '/admin', '/bookings', '/booking/', '/owner', '/redefinir-senha', '/esqueci-senha', '/confirmar-alerta', '/cancelar-alerta'];

/** EXPO_PUBLIC_SITE_URL (domínio próprio) ou o domínio de produção que a Vercel informa no build. */
export function siteUrlFrom(env: Record<string, string | undefined>): string | null {
  const explicit = env.EXPO_PUBLIC_SITE_URL?.trim();
  if (explicit) return explicit.replace(/\/$/, '');
  const vercel = env.VERCEL_PROJECT_PRODUCTION_URL?.trim();
  return vercel ? `https://${vercel.replace(/\/$/, '')}` : null;
}

export function sitemapXml(site: string): string {
  const urls = PUBLIC_PAGES.map((p) => `  <url><loc>${site}${p}</loc></url>`).join('\n');
  return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`;
}

export function robotsTxt(site: string | null): string {
  const lines = ['User-agent: *', 'Allow: /', ...PRIVATE.map((p) => `Disallow: ${p}`)];
  if (site) lines.push('', `Sitemap: ${site}/sitemap.xml`);
  return `${lines.join('\n')}\n`;
}

const PRIVATE_TITLES: [RegExp, string][] = [
  [/^\/login$/, 'Entrar'],
  [/^\/register$/, 'Criar conta'],
  [/^\/bookings$/, 'Minhas locações'],
  [/^\/owner$/, 'Área do locador'],
  [/^\/admin$/, 'Moderação'],
  [/^\/booking\/new$/, 'Nova locação'],
  [/^\/booking\/[^/]+\/pay$/, 'Pagamento'],
  [/^\/booking\/[^/]+$/, 'Locação'],
];

/** Título das telas de conta, locação e pagamento (que ficam fora do Google); null nas demais. */
export function privateTitle(path: string): string | null {
  return PRIVATE_TITLES.find(([re]) => re.test(path))?.[1] ?? null;
}
