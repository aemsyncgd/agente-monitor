/**
 * Verifica la separación por interfaz y la escala Gbps de las series de tráfico,
 * y la alineación por timestamp de TrendChart. Sin dependencias nuevas: usa el
 * strip-types nativo de Node sobre una copia temporal de los módulos fuente.
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

const tmpDir = '/tmp/opencode';
mkdirSync(tmpDir, { recursive: true });
const target = join(tmpDir, 'agente-monitor-traffic-series.ts');

const sourceOf = (relative) => readFileSync(new URL(relative, import.meta.url), 'utf8');
let adapters = sourceOf('../src/lib/api/adapters.ts');
const alias = "import { TRAFFIC_MAX_POINTS } from '$lib/config/traffic';";
if (!adapters.includes(alias)) throw new Error('No se encontró el import de TRAFFIC_MAX_POINTS');
adapters = adapters.replace(alias, 'const TRAFFIC_MAX_POINTS = 288;');

const stripTypeImports = (text) =>
  text
    .split('\n')
    .filter((line) => !/^import type .* from '\$lib/.test(line))
    .join('\n');

const series = stripTypeImports(sourceOf('../src/lib/utils/series.ts'));
const format = stripTypeImports(sourceOf('../src/lib/utils/format.ts'));
const ranges = stripTypeImports(sourceOf('../src/lib/config/trafficRanges.ts'));
const trendChart = sourceOf('../src/lib/components/ui/TrendChart.svelte');

if (!trendChart.includes('seriesLayout="overlap"')) {
  console.error('FAIL TrendChart sin seriesLayout="overlap": LayerChart apila las series y oculta la menor');
  process.exit(1);
}
console.log('PASS TrendChart sin apilado de series');

const checks = [
  'const groups = [',
  "  { label: 'WAN BESSER', name: '1sfp-sfpplus3-WAN_3-BESSER', rows: [",
  '    { time: 1, rx_bps: 6e8, tx_bps: 2e8 },',
  '    { time: 2, rx_bps: 6e8, tx_bps: 2e8 }',
  '  ] },',
  "  { label: 'vlan251_TECNOVEN', name: 'vlan251_TECNOVEN', rows: [",
  '    { time: 1, rx_bps: 2e8, tx_bps: 1e8 },',
  '    { time: 2, rx_bps: 2e8, tx_bps: 1e8 }',
  '  ] }',
  '];',
  'const out = trafficSeriesFromHistories(groups);',
  'const agg = out.find((s) => s.id === "traffic");',
  'const wanRx = out.find((s) => s.id === "traffic:wan-besser-rx");',
  'const wanTx = out.find((s) => s.id === "traffic:wan-besser-tx");',
  'const tecRx = out.find((s) => s.id === "traffic:vlan251_tecnoven-rx");',
  'const tecTx = out.find((s) => s.id === "traffic:vlan251_tecnoven-tx");',
  'const failures = [];',
  "function check(name, ok) { console.log((ok ? 'PASS ' : 'FAIL ') + name); if (!ok) failures.push(name); }",
  "check('serie agregada sigue en bps', !!agg && agg.unit === 'bps' && agg.points[0].value === 1.1e9);",
  "check('WAN BESSER RX en Gbps', !!wanRx && wanRx.unit === 'Gbps' && wanRx.points[0].value === 0.6);",
  "check('WAN BESSER TX en Gbps', !!wanTx && wanTx.unit === 'Gbps' && wanTx.points[0].value === 0.2);",
  "check('TECNOVEN RX en Gbps', !!tecRx && tecRx.unit === 'Gbps' && tecRx.points[0].value === 0.2);",
  "check('TECNOVEN TX en Gbps', !!tecTx && tecTx.unit === 'Gbps' && tecTx.points[0].value === 0.1);",
  'const partial = trafficSeriesFromHistories([groups[0], { label: "Vacía", name: "none", rows: [] }]);',
  "check('grupo vacío no borra la serie buena', partial.some((s) => s.id === 'traffic:wan-besser-rx'));",
  'const rows = buildSeriesRows([',
  '  { id: "a", label: "A", unit: "Gbps", points: [{ time: 1, value: 0.8 }, { time: 3, value: 0.9 }] },',
  '  { id: "b", label: "B", unit: "Gbps", points: [{ time: 2, value: 0.3 }] }',
  ']);',
  "check('3 filas alineadas por timestamp', rows.data.length === 3 && rows.data.every((r) => r.date instanceof Date));",
  "check('sin undefined en celdas', rows.data.every((r) => r.s0 !== undefined && r.s1 !== undefined));",
  "check('hueco es null, nunca 0', rows.data[1].s0 === null && rows.data[0].s1 === null);",
  "check('formatBps en Gbps', formatBps(1.2e9) === '1.2 Gbps');",
  'check("toGbps", toGbps(5e8) === 0.5);',
  'check("toGbps(0)", toGbps(0) === 0);',
  'check("rango 1sem", TRAFFIC_RANGES["1sem"].hours === 168 && TRAFFIC_RANGES["1sem"].every === "2m");',
  'check("rango 1d", TRAFFIC_RANGES["1d"].hours === 24 && TRAFFIC_RANGES["1d"].every === "30s");',
  'if (failures.length) { console.error(failures.join(", ")); process.exit(1); }',
  "console.log('Series de tráfico OK');"
].join('\n');

writeFileSync(target, `${adapters}\n${series}\n${format}\n${ranges}\n${checks}\n`);
try {
  process.stdout.write(execFileSync(process.execPath, ['--experimental-strip-types', target], { encoding: 'utf8' }));
} catch (error) {
  process.stderr.write(`${error.stdout || ''}${error.stderr || ''}`);
  process.exit(1);
}
