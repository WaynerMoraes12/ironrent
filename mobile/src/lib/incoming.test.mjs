import assert from 'node:assert/strict';
import { test } from 'node:test';

import { extFor, incomingPath } from './incoming.ts';

const ID = '3f2b8c1e-9a7d-4e6f-b0c2-d4e6f8a0b2c4';

test('caminho no formato que a API aceita', () => {
  assert.equal(incomingPath(7, 'Vídeo da máquina.MOV', 'video/quicktime', ID), `incoming/7/${ID}.mov`);
  assert.match(incomingPath(12, 'a.jpg', 'image/jpeg', ID), /^incoming\/12\/[0-9a-f-]{36}\.jpg$/);
});

test('extensão vem do nome, em minúsculas', () => {
  assert.equal(extFor('Posse.PDF', 'application/pdf'), '.pdf');
  assert.equal(extFor('foto.final.jpeg', ''), '.jpeg');
});

test('sem extensão no nome, usa o tipo do arquivo', () => {
  assert.equal(extFor('image', 'image/jpeg'), '.jpg');
  assert.equal(extFor('blob', 'video/quicktime'), '.mov');
  assert.equal(extFor('', 'video/mp4'), '.mp4');
  assert.equal(extFor('', 'image/heic'), '.heic');
});

test('sem extensão nem tipo conhecido, não inventa', () => {
  assert.equal(extFor('arquivo', 'application/octet-stream'), null);
  assert.equal(extFor('x.verylongext', ''), null);
});
