/** Verifica el histórico de potencia Rx/Tx sin dependencias nuevas. */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

const tmpDir = '/tmp/opencode';
mkdirSync(tmpDir, { recursive: true });
const target = join(tmpDir, 'agente-monitor-optical-history.ts');

const checks = [
  "check('rangos completos', OPTICAL_RANGE_KEYS.join(',') === '1d,1sem,1mes,3m,9m,1año');",
  "check('1mes 720h/1h', OPTICAL_RANGES['1mes'].hours === 720 && OPTICAL_RANGES['1mes'].every === '1h');",
  "check('9m 6480h/12h', OPTICAL_RANGES['9m'].hours === 6480 && OPTICAL_RANGES['9m'].every === '12h');",
  "check('1año 8760h/1d', OPTICAL_RANGES['1año'].hours === 8760 && OPTICAL_RANGES['1año'].every === '1d');",
  "check('objetivo válido', hasOpticalTarget('OLT-1', 'SERIAL-A'));",
  "check('objetivo vacío', !hasOpticalTarget('  ', 'SERIAL-A') && !hasOpticalTarget('OLT-1', null));",
  'const series = opticalSeries([',
  "  { time: '2026-11-05T00:00:00Z', rx: -19.3, tx: 2.3 },",
  "  { time: '2026-11-06T00:00:00Z', rx: null, tx: 2.4 }",
  ']);',
  "const rx = series.find((s) => s.id === 'optical-rx');",
  "const tx = series.find((s) => s.id === 'optical-tx');",
  "check('dos series dBm', series.length === 2 && rx.unit === 'dBm' && tx.unit === 'dBm');",
  "check('rx omite nulos', rx.points.length === 1 && rx.points[0].value === -19.3);",
  "check('tx conserva ambos', tx.points.length === 2 && tx.points[1].value === 2.4);",
  "check('tiempo en segundos', rx.points[0].time === Date.parse('2026-11-05T00:00:00Z') / 1000);",
  "check('fecha inválida se descarta', opticalSeries([{ time: 'no-es-fecha', rx: -1, tx: null }]).every((s) => s.points.length === 0));",
  'const stats = opticalSummaryStats({',
  '  rx_mean: -19.36, rx_min: -20.2, rx_max: -18.9,',
  '  tx_mean: 2.33, tx_min: 2.2, tx_max: 2.4, samples: 30',
  '});',
  "check('stat rx media', stats[0].value === '-19.36 dBm');",
  "check('stat rx min/max', stats[1].value === '-20.20 / -18.90 dBm');",
  "check('stat tx media', stats[2].value === '2.33 dBm');",
  "check('stat muestras', stats[3].value === '30');",
  "check('stats nulos', opticalSummaryStats(null)[0].value === '—' && opticalSummaryStats(null)[3].value === '0');",
  'if (failures.length) { console.error(failures.join(", ")); process.exit(1); }',
  "console.log('Histórico óptico OK');"
].join('\n');

const header = [
  'const failures: string[] = [];',
  "function check(name: string, ok: boolean) { console.log((ok ? 'PASS ' : 'FAIL ') + name); if (!ok) failures.push(name); }"
].join('\n');

const read = (relative) => readFileSync(new URL(relative, import.meta.url), 'utf8');
const stripTypeImports = (text) =>
  text.split('\n').filter((line) => !/^import type .* from '\$lib/.test(line)).join('\n');

const config = read('../src/lib/config/opticalRanges.ts');
const utils = stripTypeImports(read('../src/lib/utils/optical.ts'));

writeFileSync(target, `${header}\n${config}\n${utils}\n${checks}\n`);
try {
  process.stdout.write(execFileSync(process.execPath, ['--experimental-strip-types', target], { encoding: 'utf8' }));
} catch (error) {
  process.stderr.write(`${error.stdout || ''}${error.stderr || ''}`);
  process.exit(1);
}
