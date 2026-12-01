import test from 'node:test';
import assert from 'node:assert/strict';
import { buildClientsCsv, csvEscapeCell } from './csv.ts';

test('csvEscapeCell quotes commas, quotes, and newlines', () => {
  assert.equal(csvEscapeCell('a,b'), '"a,b"');
  assert.equal(csvEscapeCell('a"b'), '"a""b"');
  assert.equal(csvEscapeCell('a\nb'), '"a\nb"');
  assert.equal(csvEscapeCell('simple'), 'simple');
  assert.equal(csvEscapeCell(null), '');
  assert.equal(csvEscapeCell(undefined), '');
});

test('buildClientsCsv unions ficha keys and includes infra/history json', () => {
  const csv = buildClientsCsv([
    {
      query: 'A1',
      found: true,
      ficha: { serial_onu: 'A1', nombre: 'Alice', olt: 'OLT-1', rx_power: -20.5 },
      historico_30d: { dias_offline: 2, muestras: [{ status: 1 }] },
      infraestructura: [{ name: 'OLT-1', estado_ping: 'up' }]
    },
    {
      query: 'B2',
      found: false,
      motivo: 'sin_datos',
      ficha: null,
      historico_30d: {},
      infraestructura: []
    }
  ] as any);

  assert.ok(csv.startsWith('\uFEFF'));
  const lines = csv.replace(/^\uFEFF/, '').split('\n');
  const header = lines[0];
  assert.ok(header.includes('query'));
  assert.ok(header.includes('found'));
  assert.ok(header.includes('serial_onu'));
  assert.ok(header.includes('nombre'));
  assert.ok(header.includes('olt'));
  assert.ok(header.includes('rx_power'));
  assert.ok(header.includes('historial_dias_offline'));
  assert.ok(header.includes('infraestructura_json'));
  assert.ok(header.includes('historial_muestras_json'));
  assert.ok(lines[1].includes('A1'));
  assert.ok(lines[1].includes('Alice'));
  assert.ok(lines[2].includes('B2'));
  assert.ok(lines[2].includes('false'));
});

test('csvEscapeCell handles formula injection without mangling negative numbers', () => {
  assert.equal(csvEscapeCell('=SUM(1,2)'), "\"'=SUM(1,2)\"");
  assert.equal(csvEscapeCell(' =SUM(1,2)'), "\"' =SUM(1,2)\"");
  assert.equal(csvEscapeCell('@cmd'), "'@cmd");
  assert.equal(csvEscapeCell('-20.5'), '-20.5');
  assert.equal(csvEscapeCell(-20.5), '-20.5');
});

test('buildClientsCsv includes result metadata and keeps found=false detail empty', () => {
  const csv = buildClientsCsv([
    {
      query: 'M1',
      found: false,
      motivo: 'mac_ambigua',
      candidatos: 3,
      fuente: 'olt_fdb',
      advertencia: 'ambigua',
      ficha: null,
      historico_30d: {},
      infraestructura: []
    }
  ] as any);
  const lines = csv.replace(/^\uFEFF/, '').split('\n');
  assert.ok(lines[0].includes('candidatos'));
  assert.ok(lines[0].includes('fuente'));
  assert.ok(lines[0].includes('advertencia'));
  assert.ok(lines[1].includes('mac_ambigua'));
  assert.ok(lines[1].includes('olt_fdb'));
  assert.ok(lines[1].includes('ambigua'));
});
