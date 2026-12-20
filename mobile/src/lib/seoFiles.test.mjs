import assert from 'node:assert/strict';
import { test } from 'node:test';

import { PUBLIC_PAGES, robotsTxt, siteUrlFrom, sitemapXml, privateTitle } from './seoFiles.ts';

test('o endereço do site vem da configuração ou do domínio de produção da Vercel', () => {
  assert.equal(siteUrlFrom({ EXPO_PUBLIC_SITE_URL: 'https://ironrent.com.br/' }), 'https://ironrent.com.br');
  assert.equal(siteUrlFrom({ VERCEL_PROJECT_PRODUCTION_URL: 'ironrent.vercel.app' }), 'https://ironrent.vercel.app');
  assert.equal(siteUrlFrom({}), null);
});

test('sitemap lista só as páginas públicas, com endereço completo', () => {
  const xml = sitemapXml('https://ironrent.com.br');
  assert.match(xml, /^<\?xml version="1.0" encoding="UTF-8"\?>/);
  for (const p of PUBLIC_PAGES) assert.ok(xml.includes(`<loc>https://ironrent.com.br${p}</loc>`), p);
  assert.ok(!xml.includes('com.br/conta<') && !xml.includes('com.br/admin<'));
});

test('robots fecha as áreas de conta e aponta o sitemap', () => {
  const txt = robotsTxt('https://ironrent.com.br');
  assert.match(txt, /User-agent: \*/);
  for (const p of ['/conta', '/admin', '/booking/', '/owner', '/redefinir-senha']) assert.ok(txt.includes(`Disallow: ${p}`), p);
  assert.ok(txt.includes('Sitemap: https://ironrent.com.br/sitemap.xml'));
  assert.ok(!robotsTxt(null).includes('Sitemap:'));
});

test('telas privadas ganham título e ficam fora do Google', () => {
  assert.equal(privateTitle('/login'), 'Entrar');
  assert.equal(privateTitle('/register'), 'Criar conta');
  assert.equal(privateTitle('/bookings'), 'Minhas locações');
  assert.equal(privateTitle('/owner'), 'Área do locador');
  assert.equal(privateTitle('/admin'), 'Moderação');
  assert.equal(privateTitle('/booking/new'), 'Nova locação');
  assert.equal(privateTitle('/booking/12'), 'Locação');
  assert.equal(privateTitle('/booking/12/pay'), 'Pagamento');
});

test('páginas públicas não recebem título de tela privada', () => {
  for (const p of ['/', '/buscar', '/anuncie', '/equipment/3', '/conta', '/ownerx']) assert.equal(privateTitle(p), null);
});
