// Depois de "expo export": grava dist/robots.txt e dist/sitemap.xml com o endereço do site,
// usa a página "não encontrada" do app como 404.html e tira a página de depuração /_sitemap.
import { copyFileSync, existsSync, rmSync, writeFileSync } from 'node:fs';

import { robotsTxt, siteUrlFrom, sitemapXml } from '../src/lib/seoFiles.ts';

const site = siteUrlFrom(process.env);
writeFileSync('dist/robots.txt', robotsTxt(site));
if (site) writeFileSync('dist/sitemap.xml', sitemapXml(site));
if (existsSync('dist/+not-found.html')) copyFileSync('dist/+not-found.html', 'dist/404.html');
rmSync('dist/_sitemap.html', { force: true });
console.log(site ? `robots.txt e sitemap.xml para ${site}` : 'robots.txt sem sitemap (defina EXPO_PUBLIC_SITE_URL)');
