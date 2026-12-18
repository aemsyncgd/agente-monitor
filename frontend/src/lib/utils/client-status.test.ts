import test from 'node:test';
import assert from 'node:assert/strict';
import { clientServiceStatus } from './client-status.ts';

test('prefiere el estado OLT sobre el estado administrativo de WISP', () => {
  const ficha = { estado_olt: 'Online (3)', estado_servicio: 'activo' };

  assert.equal(clientServiceStatus(ficha), 'Online (3)');
});

test('usa el estado de WISP cuando no hay estado OLT', () => {
  const ficha = { estado_servicio: 'activo' };

  assert.equal(clientServiceStatus(ficha), 'activo');
});

test('devuelve undefined cuando no hay ningún estado', () => {
  assert.equal(clientServiceStatus({}), undefined);
  assert.equal(clientServiceStatus(null), undefined);
  assert.equal(clientServiceStatus(undefined), undefined);
});
