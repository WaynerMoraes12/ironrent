// Depois de "expo export": grava dist/robots.txt e dist/sitemap.xml com o endereço do site.
import { writeFileSync } from 'node:fs';

import { robotsTxt, siteUrlFrom, sitemapXml } from '../src/lib/seoFiles.ts';

const site = siteUrlFrom(process.env);
writeFileSync('dist/robots.txt', robotsTxt(site));
if (site) writeFileSync('dist/sitemap.xml', sitemapXml(site));
console.log(site ? `robots.txt e sitemap.xml para ${site}` : 'robots.txt sem sitemap (defina EXPO_PUBLIC_SITE_URL)');
