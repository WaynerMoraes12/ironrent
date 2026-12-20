import assert from 'node:assert/strict';
import { test } from 'node:test';

import { formatCpfCnpj, normalizePix, onlyDigits, validCnpj, validCpf, validCpfCnpj } from './br.ts';

test('CPF com dígito verificador', () => {
  assert.equal(validCpf('529.982.247-25'), true);
  assert.equal(validCpf('529.982.247-24'), false);
  assert.equal(validCpf('111.111.111-11'), false); // repetidos passam na conta, mas não existem
  assert.equal(validCpf('5299822472'), false);
});

test('CNPJ com dígito verificador', () => {
  assert.equal(validCnpj('11.222.333/0001-81'), true);
  assert.equal(validCnpj('11.222.333/0001-80'), false);
  assert.equal(validCnpj('00.000.000/0000-00'), false);
  assert.equal(validCpfCnpj('11222333000181'), true);
  assert.equal(validCpfCnpj('52998224725'), true);
  assert.equal(validCpfCnpj('123'), false);
});

test('formata enquanto digita', () => {
  assert.equal(onlyDigits('a1.b2-3'), '123');
  assert.equal(formatCpfCnpj('52998224725'), '529.982.247-25');
  assert.equal(formatCpfCnpj('11222333000181'), '11.222.333/0001-81');
  assert.equal(formatCpfCnpj('5299'), '529.9');
});

test('chave PIX conferida pelo tipo', () => {
  assert.deepEqual(normalizePix('529.982.247-25', 'CPF'), { key: '52998224725', error: null });
  assert.equal(normalizePix('529.982.247-24', 'CPF').error !== null, true);
  assert.deepEqual(normalizePix(' Fulano@Email.com ', 'EMAIL'), { key: 'fulano@email.com', error: null });
  assert.deepEqual(normalizePix('(11) 98765-4321', 'PHONE'), { key: '+5511987654321', error: null });
  assert.equal(normalizePix('123', 'PHONE').error !== null, true);
  assert.deepEqual(normalizePix('123e4567-e89b-12d3-a456-426614174000', 'EVP'), { key: '123e4567-e89b-12d3-a456-426614174000', error: null });
  assert.equal(normalizePix('qualquer', 'EVP').error !== null, true);
});
