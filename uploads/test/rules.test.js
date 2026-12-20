import assert from 'node:assert/strict';
import { test } from 'node:test';

import { authorize, tokenOptions, UploadError, RULES } from '../lib/rules.js';

const UUID = '3f2b8c1e9a7d4e6fb0c2d4e6f8a0b2c4';
const meOk = async (auth) => (auth === 'Bearer bom' ? { status: 200, json: async () => ({ id: 7 }) } : { status: 401, json: async () => ({}) });

async function rejects(promise, status) {
  await assert.rejects(promise, (e) => e instanceof UploadError && e.status === status);
}

test('login inválido ou ausente não ganha token', async () => {
  await rejects(authorize('Bearer ruim', meOk), 401);
  await rejects(authorize(null, meOk), 401);
  await rejects(authorize('Basic abc', meOk), 401);
});

test('API fora do ar não libera envio', async () => {
  await rejects(authorize('Bearer bom', async () => { throw new Error('rede'); }), 503);
  await rejects(authorize('Bearer bom', async () => ({ status: 500, json: async () => ({}) })), 503);
});

test('muitos envios seguidos: 429 com a mensagem da API', async () => {
  await rejects(authorize('Bearer bom', async () => ({ status: 429, json: async () => ({ detail: 'Muitas tentativas' }) })), 429);
});

test('login válido devolve o id do usuário', async () => {
  assert.equal(await authorize('Bearer bom', meOk), 7);
});

test('caminho de outro usuário é recusado', () => {
  assert.throws(() => tokenOptions(`incoming/8/${UUID}.mp4`, JSON.stringify({ kind: 'VIDEO' }), 7), (e) => e.status === 403);
});

test('caminho fora de incoming/ ou com nome inventado é recusado', () => {
  for (const p of [`media/7/${UUID}.mp4`, `incoming/7/../8/${UUID}.mp4`, 'incoming/7/video.mp4', `incoming/7/${UUID}`, `incoming/7/${UUID}.mp4/x`]) {
    assert.throws(() => tokenOptions(p, JSON.stringify({ kind: 'VIDEO' }), 7), (e) => e.status === 403, p);
  }
});

test('tipo proibido para a categoria é recusado', () => {
  assert.throws(() => tokenOptions(`incoming/7/${UUID}.exe`, JSON.stringify({ kind: 'VIDEO' }), 7), (e) => e.status === 422);
  assert.throws(() => tokenOptions(`incoming/7/${UUID}.mp4`, JSON.stringify({ kind: 'FOTO' }), 7), (e) => e.status === 422);
  assert.throws(() => tokenOptions(`incoming/7/${UUID}.pdf`, JSON.stringify({ kind: 'SCRIPT' }), 7), (e) => e.status === 422);
  assert.throws(() => tokenOptions(`incoming/7/${UUID}.pdf`, 'não é json', 7), (e) => e.status === 422);
});

test('envio válido sai com limite e tipos da categoria, sem sufixo e sem sobrescrever', () => {
  const o = tokenOptions(`incoming/7/${UUID}.mov`, JSON.stringify({ kind: 'VIDEO' }), 7);
  assert.equal(o.maximumSizeInBytes, 200 * 1024 * 1024);
  assert.ok(o.allowedContentTypes.includes('video/quicktime'));
  assert.equal(o.addRandomSuffix, false);
  assert.equal(o.allowOverwrite, false);
  assert.equal(JSON.parse(o.tokenPayload).userId, 7);
  const d = tokenOptions(`incoming/7/3f2b8c1e-9a7d-4e6f-b0c2-d4e6f8a0b2c4.pdf`, JSON.stringify({ kind: 'DOCUMENTO' }), 7);
  assert.equal(d.maximumSizeInBytes, 20 * 1024 * 1024);
});

test('limites iguais aos da API', () => {
  assert.equal(RULES.FOTO.maxBytes, 10 * 1024 * 1024);
  assert.deepEqual([...RULES.FOTO.extensions].sort(), ['.heic', '.heif', '.jpeg', '.jpg', '.png', '.webp']);
  assert.deepEqual([...RULES.DOCUMENTO.extensions].sort(), ['.jpeg', '.jpg', '.pdf', '.png']);
  assert.deepEqual([...RULES.VIDEO.extensions].sort(), ['.m4v', '.mov', '.mp4', '.webm']);
});
