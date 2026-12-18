/**
 * Verifica tipos, catálogo y operaciones de pantallas TV sin dependencias nuevas:
 * usa el strip-types nativo de Node sobre copias temporales de los módulos con el
 * alias $lib resuelto (los imports son `import type`, innecesarios en runtime).
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

const tmpDir = '/tmp/opencode';
mkdirSync(tmpDir, { recursive: true });
const target = join(tmpDir, 'agente-monitor-tv-screens.ts');
const opsTarget = join(tmpDir, 'agente-monitor-tv-screen-ops.ts');
const resolveTarget = join(tmpDir, 'agente-monitor-tv-resolve.ts');

/** Copia un módulo resolviendo los `import type ... from '$lib/...'` que Node no resuelve. */
function stripLibImport(file) {
  const source = readFileSync(new URL(file, import.meta.url), 'utf8');
  const stripped = source.replace(/^import type [^\n]* from '\$lib\/[^']+';[ \t]*\r?\n/gm, '');
  if (stripped === source) throw new Error(`No se encontró el import type de $lib en ${file}`);
  if (stripped.includes('$lib')) throw new Error(`Quedó una referencia a $lib sin resolver en ${file}`);
  return stripped;
}

const source = stripLibImport('../src/lib/config/tv-widgets.ts');

// En la fase RED el módulo de operaciones todavía no existe: se deja vacío para
// que los chequeos nuevos fallen con FAIL en vez de abortar por un import roto.
let opsSource = '';
try {
  opsSource = stripLibImport('../src/lib/config/tv-screen-ops.ts');
} catch (error) {
  if (error.code !== 'ENOENT') throw error;
}
writeFileSync(opsTarget, opsSource);

// El módulo de resolución importa `./tv-widgets` (valor, no tipo): se copia
// reescribiendo ese import hacia la copia temporal del catálogo.
let resolveSource = '';
try {
  resolveSource = stripLibImport('../src/lib/config/tv-resolve.ts').replace(
    /from '\.\/tv-widgets'/g,
    "from './agente-monitor-tv-screens.ts'"
  );
} catch (error) {
  if (error.code !== 'ENOENT') throw error;
}
writeFileSync(resolveTarget, resolveSource);

const checks = [
  "import * as ops from './agente-monitor-tv-screen-ops.ts';",
  "import * as resolve from './agente-monitor-tv-resolve.ts';",
  'const failures = [];',
  "function check(name, ok) { console.log((ok ? 'PASS ' : 'FAIL ') + name); if (!ok) failures.push(name); }",
  "check('slugify normaliza acentos y signos', slugify('Mi Pantalla TV!') === 'mi-pantalla-tv');",
  "check('uniqueId agrega sufijo tras colisión', uniqueId('Pantalla', [{id:'pantalla'},{id:'pantalla-2'}]) === 'pantalla-3');",
  "const kpi = catalogFor('kpi');",
  "check('catalogFor(kpi) incluye summary/health y device/cpuPct', kpi.some(e => e.source === 'summary' && e.item === 'health') && kpi.some(e => e.source === 'device' && e.item === 'cpuPct'));",
  "check('catalogFor(table) no incluye source text', catalogFor('table').every(e => e.source !== 'text'));",
  "const fresh = defaultScreen('Prueba', []);",
  "check('defaultScreen crea pantalla editable', fresh.builtin === false && fresh.columns === 12 && Array.isArray(fresh.widgets) && fresh.widgets.length === 0);",
  "const originalScreen = { id: 'pantalla', name: 'Pantalla', builtin: true, columns: 12, widgets: [{ id: 'w1', kind: 'kpi', title: 'Salud', layout: { x: 1, y: 2, w: 3, h: 4 }, binding: { source: 'summary', item: 'health' }, params: { decimals: 1 } }], createdAt: '', updatedAt: '' };",
  'const copy = cloneScreen(originalScreen, [originalScreen]);',
  "check('cloneScreen conserva binding/layout y cambia id', copy.id !== originalScreen.id && copy.builtin === false && JSON.stringify(copy.widgets[0].binding) === JSON.stringify(originalScreen.widgets[0].binding) && JSON.stringify(copy.widgets[0].layout) === JSON.stringify(originalScreen.widgets[0].layout));",
  "const builtin = { id: 'backbone', name: 'Backbone', builtin: true, columns: 12, widgets: [], createdAt: '', updatedAt: '' };",
  "check('deleteScreen conserva las plantillas builtin', typeof ops.deleteScreen === 'function' && ops.deleteScreen([builtin], 'backbone').length === 1 && ops.deleteScreen([builtin], 'backbone')[0].id === 'backbone');",
  "check('renameScreen conserva id y widgets', typeof ops.renameScreen === 'function' && (() => { const renamed = ops.renameScreen(builtin, 'Otro nombre'); return renamed.id === 'backbone' && renamed.name === 'Otro nombre' && JSON.stringify(renamed.widgets) === JSON.stringify(builtin.widgets); })());",
  "const occupied = { id: 'ocupada', name: 'Ocupada', builtin: false, columns: 12, widgets: [{ id: 'w1', kind: 'kpi', title: 'Salud', layout: { x: 0, y: 0, w: 3, h: 2 }, binding: { source: 'summary', item: 'health' }, params: {} }], createdAt: '', updatedAt: '' };",
  "check('firstFreeCell devuelve {x:3,y:0} tras widget en 0,0', typeof ops.firstFreeCell === 'function' && JSON.stringify(ops.firstFreeCell(occupied, 3, 2)) === JSON.stringify({ x: 3, y: 0 }));",
  "check('moveWidget acota x e y a la rejilla', typeof ops.moveWidget === 'function' && (() => { const moved = ops.moveWidget(occupied, 'w1', 99, -5); return moved.widgets[0].layout.x <= occupied.columns - 3 && moved.widgets[0].layout.y >= 0; })());",
  "check('restoreBuiltins reinserta backbone y olts', typeof ops.restoreBuiltins === 'function' && (() => { const ids = ops.restoreBuiltins([]).map(s => s.id); return ids.includes('backbone') && ids.includes('olts'); })());",
  "const baseEntry = catalogFor('kpi').find(e => e.source === 'summary' && e.item === 'health');",
  "const base = defaultWidget(baseEntry, 0, 0);",
  "check('normalizeBinding aplica source e item y sincroniza la unidad', typeof normalizeBinding === 'function' && (() => { const cpu = catalogFor('kpi').find(e => e.source === 'device' && e.item === 'cpuPct'); const next = normalizeBinding(base, cpu); return next.binding.item === 'cpuPct' && next.binding.source === 'device' && next.params.unit === cpu.unit; })());",
  "check('normalizeBinding limpia deviceId/interfaceName si el origen no los usa', typeof normalizeBinding === 'function' && (() => { const stale = { ...base, binding: { source: 'summary', deviceId: 'dev-1', interfaceName: 'ether1', item: 'health' } }; const next = normalizeBinding(stale, baseEntry); return next.binding.deviceId === undefined && next.binding.interfaceName === undefined; })());",
  "check('reemplazo integro por id tras normalizeBinding no arrastra deviceId/interfaceName ni params viejos', typeof normalizeBinding === 'function' && (() => { const entry3 = catalogFor('kpi').find(e => e.source === 'summary' && e.item === 'avgLatencyMs'); const widget2 = { ...base, id: 'w2', binding: { source: 'device', deviceId: 'dev-9', interfaceName: 'ether1', item: 'cpuPct' }, params: { decimals: 2, warn: 80, critical: 90, range: '24h', unit: '%' } }; const normalized = normalizeBinding(widget2, entry3); const widgets = [widget2, { ...widget2, id: 'w1' }].map(w => (w.id === normalized.id ? normalized : w)); const replaced = widgets.find(w => w.id === normalized.id); return replaced.binding.deviceId === undefined && replaced.binding.interfaceName === undefined && replaced.binding.source === entry3.source && replaced.binding.item === entry3.item && JSON.stringify(replaced.params) === JSON.stringify({ unit: entry3.unit }); })());",
  "const snap = { summary: { health: 'ok', totalDevices: 2, onlineDevices: 2, totalOnus: 10, onlineOnus: 10, opticalAlerts: 0, criticalAlerts: 0, warningAlerts: 0, avgLatencyMs: 12.5 }, mikrotiks: [{ id: 'rb1', cpuPct: 42 }], olts: [], links: [{ id: 'l1', name: 'A-B', from: 'A', to: 'B', status: 'ok' }, { id: 'l2', name: 'C-D', from: 'C', to: 'D', status: 'warning' }], series: [{ id: 'traffic', label: 'Trafico', unit: 'bps', points: [{ time: 1, value: 2 }] }] };",
  "const cfg = {};",
  "check('resolveValue devuelve null si el campo no existe', typeof resolve.resolveValue === 'function' && resolve.resolveValue({ source: 'summary', item: 'opticalWarnings' }, snap, cfg).value === null);",
  "check('resolveValue lee summary/health', typeof resolve.resolveValue === 'function' && resolve.resolveValue({ source: 'summary', item: 'health' }, snap, cfg).value === snap.summary.health);",
  "check('resolveRows(links) devuelve una fila por enlace', typeof resolve.resolveRows === 'function' && resolve.resolveRows({ source: 'table', item: 'links' }, snap).length === snap.links.length);",
  "check('resolveSeries encuentra la serie y devuelve [] si falta', typeof resolve.resolveSeries === 'function' && resolve.resolveSeries({ source: 'series', item: 'traffic' }, snap).length === 1 && resolve.resolveSeries({ source: 'series', item: 'nope' }, snap).length === 0);",
  "if (failures.length) { console.error('Fallos: ' + failures.join(', ')); process.exit(1); }",
  "console.log('Tipos, catálogo y operaciones TV OK');"
].join('\n');

writeFileSync(target, `${source}\n${checks}\n`);
try {
  process.stdout.write(execFileSync(process.execPath, ['--experimental-strip-types', target], { encoding: 'utf8' }));
} catch (error) {
  process.stderr.write(`${error.stdout || ''}${error.stderr || ''}`);
  process.exit(1);
}
