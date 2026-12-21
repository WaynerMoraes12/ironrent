import assert from 'node:assert/strict';
import { test } from 'node:test';

import { BOOKING_STEPS, bookingTimeline, idempotencyKey, periodCheck, periodDays, periodText } from './period.ts';

test('dias contam a retirada e a devolução', () => {
  assert.equal(periodDays('2027-03-10', '2027-03-10'), 1);
  assert.equal(periodDays('2027-03-10', '2027-03-12'), 3);
  assert.equal(periodDays('2027-02-27', '2027-03-02'), 4); // atravessa fevereiro
  assert.equal(periodDays('2027-03-12', '2027-03-10'), 0);
});

test('o período diz o que falta antes de buscar', () => {
  const hoje = '2027-03-01';
  assert.equal(periodCheck(null, null, hoje), null); // sem datas é válido: busca tudo
  assert.equal(periodCheck('2027-03-10', null, hoje), 'Escolha também a devolução.');
  assert.equal(periodCheck(null, '2027-03-10', hoje), 'Escolha também a retirada.');
  assert.equal(periodCheck('2027-02-28', '2027-03-02', hoje), 'A retirada já passou.');
  assert.equal(periodCheck('2027-03-10', '2027-03-09', hoje), 'A devolução vem depois da retirada.');
  assert.equal(periodCheck('2027-03-01', '2027-07-01', hoje), 'Períodos de até 90 dias por busca.');
  assert.equal(periodCheck('2027-03-01', '2027-03-01', hoje), null);
});

test('texto do período para o resumo', () => {
  assert.equal(periodText('2027-03-10', '2027-03-12'), '3 diárias');
  assert.equal(periodText('2027-03-10', '2027-03-10'), '1 diária');
});

test('chave de idempotência é nova a cada pedido e só tem caracteres seguros', () => {
  const a = idempotencyKey();
  const b = idempotencyKey();
  assert.notEqual(a, b);
  assert.match(a, /^[A-Za-z0-9-]{16,80}$/);
});

test('etapas da reserva, na ordem', () => {
  assert.deepEqual(
    BOOKING_STEPS.map((s) => s.label),
    ['Período', 'Revisão e termo', 'Pagamento', 'Confirmada'],
  );
});

test('linha do tempo da locação marca o que já aconteceu', () => {
  const t = (status) => bookingTimeline(status).map((s) => `${s.label}:${s.state}`);
  assert.deepEqual(t('PRE_RESERVADA'), [
    'Pré-reservada:atual',
    'Paga:proxima',
    'Retirada:proxima',
    'Devolvida:proxima',
    'Concluída:proxima',
  ]);
  assert.deepEqual(t('PAGA'), ['Pré-reservada:feita', 'Paga:atual', 'Retirada:proxima', 'Devolvida:proxima', 'Concluída:proxima']);
  assert.deepEqual(t('EM_ANDAMENTO'), ['Pré-reservada:feita', 'Paga:feita', 'Retirada:atual', 'Devolvida:proxima', 'Concluída:proxima']);
  assert.deepEqual(t('EM_DISPUTA'), ['Pré-reservada:feita', 'Paga:feita', 'Retirada:feita', 'Devolvida:atual', 'Concluída:proxima']);
  assert.deepEqual(t('CONCLUIDA'), ['Pré-reservada:feita', 'Paga:feita', 'Retirada:feita', 'Devolvida:feita', 'Concluída:feita']);
  assert.equal(bookingTimeline('CANCELADA'), null); // fora do caminho: a tela mostra o aviso, não a linha
  assert.equal(bookingTimeline('EXPIRADA'), null);
});

test('o período escolhido precisa caber na agenda da máquina', async () => {
  const { rangeProblem } = await import('./period.ts');
  const days = [
    { date: '2027-03-10', free_units: 2 },
    { date: '2027-03-11', free_units: 1 },
    { date: '2027-03-12', free_units: 0 },
    { date: '2027-03-13', free_units: 2 },
  ];
  assert.equal(rangeProblem(days, '2027-03-10', '2027-03-11', 1), null);
  assert.equal(rangeProblem(days, '2027-03-10', '2027-03-11', 2), 'Não há 2 unidades livres em todos os dias. Veja a agenda.');
  assert.equal(rangeProblem(days, '2027-03-11', '2027-03-13', 1), 'A máquina não está livre em todos os dias. Veja a agenda.');
  assert.equal(rangeProblem(days, '2027-03-13', '2027-03-20', 1), 'A agenda mostra os próximos 90 dias. Escolha datas dentro dela.');
  assert.equal(rangeProblem(days, '2027-03-09', '2027-03-10', 1), 'A agenda mostra os próximos 90 dias. Escolha datas dentro dela.');
  assert.equal(rangeProblem(days, '2027-03-11', '2027-03-10', 1), 'A devolução vem depois da retirada.');
});
