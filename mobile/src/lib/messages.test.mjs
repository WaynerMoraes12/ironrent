import assert from 'node:assert/strict';
import { test } from 'node:test';

import { messageTime, unreadLabel } from './messages.ts';

// horário de Brasília (UTC-3): 2027-03-10T15:32Z = 12:32 local
const now = new Date('2027-03-10T20:00:00Z');

test('hora da mensagem: hoje, ontem ou a data', () => {
  assert.equal(messageTime('2027-03-10T15:32:00Z', now), 'hoje, 12:32');
  assert.equal(messageTime('2027-03-09T12:05:00Z', now), 'ontem, 09:05');
  assert.equal(messageTime('2027-03-02T11:00:00Z', now), '2 mar, 08:00');
});

test('virada do dia segue o horário de Brasília, não o UTC', () => {
  // 01:30Z do dia 11 ainda é 22:30 do dia 10 em Brasília
  assert.equal(messageTime('2027-03-11T01:30:00Z', new Date('2027-03-11T02:00:00Z')), 'hoje, 22:30');
});

test('aviso de mensagens novas', () => {
  assert.equal(unreadLabel(1), '1 mensagem nova');
  assert.equal(unreadLabel(3), '3 mensagens novas');
  assert.equal(unreadLabel(0), null);
});

test('a conversa fecha como no servidor: expirada, ou 30 dias depois do fim', async () => {
  const { threadClosed } = await import('./messages.ts');
  const b = (status, end_date, returned_date = null) => ({ status, end_date, returned_date });
  assert.equal(threadClosed(b('EXPIRADA', '2027-03-12'), '2027-03-01'), true);
  assert.equal(threadClosed(b('CONCLUIDA', '2027-03-12'), '2027-04-11'), false);
  assert.equal(threadClosed(b('CONCLUIDA', '2027-03-12'), '2027-04-12'), true);
  assert.equal(threadClosed(b('CONCLUIDA', '2027-03-12', '2027-03-14'), '2027-04-12'), false); // devolveu depois
  assert.equal(threadClosed(b('CANCELADA', '2027-03-12'), '2027-05-01'), true);
  assert.equal(threadClosed(b('EM_DISPUTA', '2027-03-12'), '2027-09-01'), false);
});
