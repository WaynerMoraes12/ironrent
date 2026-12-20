// Confere o vercel.json da raiz contra as rotas do app e a API (o build da Vercel não roda aqui).
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import { test } from 'node:test';

const ROOT = new URL('../../../', import.meta.url);
const vercel = JSON.parse(readFileSync(new URL('vercel.json', ROOT), 'utf8'));
const APP = new URL('mobile/src/app/', ROOT).pathname.replace(/^\/([A-Za-z]:)/, '$1');

function routes(dir = APP) {
  return readdirSync(dir).flatMap((name) => {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) return routes(full);
    if (!/\.tsx$/.test(name) || name.startsWith('_') || name.startsWith('+')) return [];
    const rel = relative(APP, full).split(sep).join('/').replace(/\.tsx$/, '').replace(/\/index$/, '').replace(/\([^)]+\)\//g, '');
    return [`/${rel}`];
  });
}

test('cada página com [parâmetro] tem reescrita para o HTML gerado', () => {
  const dynamic = routes().filter((r) => r.includes('['));
  assert.ok(dynamic.length >= 4);
  const rewrites = vercel.services.web.rewrites;
  for (const r of dynamic) {
    const source = r.replace(/\[(\w+)\]/g, ':$1');
    const rule = rewrites.find((w) => w.source === source);
    assert.ok(rule, `falta reescrita para ${source}`);
    assert.equal(rule.destination, `${r}.html`);
  }
});

test('reescritas com mais partes vêm antes das mais curtas', () => {
  const sources = vercel.services.web.rewrites.map((w) => w.source);
  sources.forEach((s, i) => {
    for (const earlier of sources.slice(0, i)) assert.ok(!s.startsWith(`${earlier}/`), `${s} fica escondida por ${earlier}`);
  });
});

test('roteamento: /api para a API (com o prefixo), /uploads para o token, o resto para o site', () => {
  const top = vercel.rewrites;
  assert.deepEqual(top[0], { source: '/api/:path*', destination: { service: 'api' } });
  assert.equal(top[1].destination.service, 'uploads');
  assert.equal(top.at(-1).destination.service, 'web');
  assert.equal(vercel.services.api.runtime, 'container');
  assert.equal(vercel.services.web.outputDirectory, 'dist');
});

test('o token de envio fica em /uploads/api/token, onde o site o procura', () => {
  const rule = vercel.rewrites.find((w) => w.destination.service === 'uploads');
  assert.equal(rule.source, '/uploads/:path*');
  assert.equal(rule.destination.path, '/:path*');
  assert.ok(statSync(new URL('uploads/api/token.js', ROOT)).isFile());
  assert.match(readFileSync(new URL('mobile/src/lib/upload.web.ts', ROOT), 'utf8'), /'\/uploads\/api\/token'/);
});

test('tarefas a cada 15 minutos na rota da API', () => {
  assert.deepEqual(vercel.schedules.tick, { schedule: '*/15 * * * *', path: '/api/tasks/tick' });
});

test('cabeçalhos de segurança em todas as respostas', () => {
  const all = vercel.headers.find((h) => h.source === '/(.*)');
  const names = Object.fromEntries(all.headers.map((h) => [h.key.toLowerCase(), h.value]));
  assert.equal(names['x-content-type-options'], 'nosniff');
  assert.equal(names['x-frame-options'], 'DENY');
  assert.ok(names['referrer-policy']);
  assert.match(names['permissions-policy'], /geolocation=\(self\)/);
  assert.match(names['strict-transport-security'], /max-age=\d+/);
});
