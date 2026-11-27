/** Verifica columnas y helpers de los modales de detalle de equipos. */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

const tmpDir = '/tmp/opencode';
mkdirSync(tmpDir, { recursive: true });
const target = join(tmpDir, 'agente-monitor-device-details.ts');

const sourceOf = (relative) =>
  readFileSync(new URL(relative, import.meta.url), 'utf8').replace(/^import[\s\S]*?;\s*$/gm, '');

const checks = [
  "check('17 columnas legacy', IFACE_COLUMNS.length === 17);",
  "check('10 columnas por defecto', DEFAULT_IFACE_COLUMNS.length === 10);",
  "check('visibles en orden', visibleIfaceColumns(['name', 'rx_bps']).map((c) => c.key).join(',') === 'name,rx_bps');",
  "check('fila parcial no lanza', ifaceCell(IFACE_COLUMNS[0], {}) === '—');",
  "check('fila parcial en columna numerica', ifaceCell(IFACE_COLUMNS.find((c) => c.key === 'rx_bps'), {}) === '0 bps');",
  'if (failures.length) { console.error(failures.join(", ")); process.exit(1); }',
  "console.log('Columnas de detalle OK');"
].join('\n');

const prelude = [
  'const failures = [];',
  "function check(name, ok) { console.log((ok ? 'PASS ' : 'FAIL ') + name); if (!ok) failures.push(name); }"
].join('\n');

writeFileSync(
  target,
  `${sourceOf('../src/lib/utils/format.ts')}\n${sourceOf('../src/lib/config/deviceColumns.ts')}\n${prelude}\n${checks}\n`
);
try {
  process.stdout.write(execFileSync(process.execPath, ['--experimental-strip-types', target], { encoding: 'utf8' }));
} catch (error) {
  process.stderr.write(`${error.stdout || ''}${error.stderr || ''}`);
  process.exit(1);
}
