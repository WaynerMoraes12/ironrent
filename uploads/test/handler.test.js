import assert from 'node:assert/strict';
import { test } from 'node:test';

import { makeHandler } from '../lib/handler.js';

const UUID = '3f2b8c1e9a7d4e6fb0c2d4e6f8a0b2c4';
const TOKEN = 'vercel_blob_rw_abcdefghijklmnop_segredosegredosegredo123';
const calls = [];
const fakeFetch = async (url, init) => {
  calls.push({ url: String(url), method: init?.method, auth: init?.headers?.authorization });
  return init?.headers?.authorization === 'Bearer bom'
    ? new Response(JSON.stringify({ id: 7 }), { status: 200 })
    : new Response('{}', { status: 401 });
};
const handler = makeHandler({ fetchImpl: fakeFetch, token: TOKEN, apiBase: 'https://site.test/api' });

function request(pathname, kind, auth) {
  const body = { type: 'blob.generate-client-token', payload: { pathname, clientPayload: JSON.stringify({ kind }), multipart: false } };
  return new Request('https://site.test/uploads/api/token', {
    method: 'POST',
    headers: { 'content-type': 'application/json', ...(auth ? { authorization: auth } : {}) },
    body: JSON.stringify(body),
  });
}

test('gera o token para o próprio envio e confere o login na API', async () => {
  const res = await handler(request(`incoming/7/${UUID}.mp4`, 'VIDEO', 'Bearer bom'));
  assert.equal(res.status, 200);
  const out = await res.json();
  assert.equal(out.type, 'blob.generate-client-token');
  assert.match(out.clientToken, /^vercel_blob_client_/);
  assert.equal(calls.at(-1).url, 'https://site.test/api/uploads/authorize');
  assert.equal(calls.at(-1).method, 'POST');
});

test('sem login: 401 e nenhum token', async () => {
  const res = await handler(request(`incoming/7/${UUID}.mp4`, 'VIDEO', null));
  assert.equal(res.status, 401);
  assert.equal((await res.json()).clientToken, undefined);
});

test('caminho de outro usuário: 403', async () => {
  const res = await handler(request(`incoming/9/${UUID}.mp4`, 'VIDEO', 'Bearer bom'));
  assert.equal(res.status, 403);
});

test('tipo proibido: 422 com a mensagem para a pessoa', async () => {
  const res = await handler(request(`incoming/7/${UUID}.exe`, 'VIDEO', 'Bearer bom'));
  assert.equal(res.status, 422);
  assert.match((await res.json()).error, /não aceito/);
});

test('corpo que não é JSON: 400', async () => {
  const res = await handler(new Request('https://site.test/uploads/api/token', { method: 'POST', headers: { authorization: 'Bearer bom' }, body: 'x' }));
  assert.equal(res.status, 400);
});
