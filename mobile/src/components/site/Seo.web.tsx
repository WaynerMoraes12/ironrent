/** Título, descrição e Open Graph da página. No web, o React 19 leva estas tags para o <head> (também no build estático). */
const SITE = process.env.EXPO_PUBLIC_SITE_URL?.replace(/\/$/, '') ?? '';

/** noindex: telas de conta, de locação e de pagamento, que não servem para quem chega pelo Google. */
export function Seo({ title, description, path, noindex }: { title: string; description?: string; path: string; noindex?: boolean }) {
  const full = title.includes('IronRent') ? title : `${title} | IronRent`;
  return (
    <>
      <title>{full}</title>
      {description ? <meta name="description" content={description} /> : null}
      {noindex ? <meta name="robots" content="noindex" /> : null}
      <meta property="og:title" content={full} />
      {description ? <meta property="og:description" content={description} /> : null}
      <meta property="og:type" content="website" />
      <meta property="og:locale" content="pt_BR" />
      <meta property="og:site_name" content="IronRent" />
      {SITE ? <meta property="og:url" content={`${SITE}${path}`} /> : null}
      {SITE ? <link rel="canonical" href={`${SITE}${path}`} /> : null}
    </>
  );
}
