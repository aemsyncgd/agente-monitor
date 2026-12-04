/**
 * Verifica los 4 indicadores del menú Logs: críticos, avisos, informativos y
 * total, sumando equipos + eventos de clientes + anomalías ópticas.
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

const tmpDir = '/tmp/opencode';
mkdirSync(tmpDir, { recursive: true });
const target = join(tmpDir, 'agente-monitor-log-indicators.ts');

let source = readFileSync(new URL('../src/lib/logs/indicator-counts.ts', import.meta.url), 'utf8');
source = source
  .split('\n')
  .filter((line) => !/^import type .* from '\$lib/.test(line))
  .join('\n');

const checks = [
  'const equipment = [',
  '  {severity:"critical"}, {severity:"critical"}, {severity:"warning"}, {severity:"info"}',
  '];',
  'const clientsSyslog = [{severity:"critical"}, {severity:"warning"}, {severity:"warning"}];',
  'const clientsOptical = [{severity:"warning"}, {severity:"info"}, {severity:"info"}];',
  'const counts = countLogIndicators({equipment, clientsSyslog, clientsOptical});',
  'const empty = countLogIndicators({equipment:[], clientsSyslog:[], clientsOptical:[]});',
  'const failures = [];',
  "function check(name, ok) { console.log((ok ? 'PASS ' : 'FAIL ') + name); if (!ok) failures.push(name); }",
  "check('críticos suman equipos y clientes', counts.critical === 3);",
  "check('avisos suman equipos y clientes', counts.warning === 4);",
  "check('informativos suman equipos y ópticas', counts.info === 3);",
  "check('total es la suma de los tres', counts.total === 10);",
  "check('total coincide con críticos+avisos+info', counts.total === counts.critical + counts.warning + counts.info);",
  "check('sin datos todo en cero', empty.critical === 0 && empty.warning === 0 && empty.info === 0 && empty.total === 0);",
  "if (failures.length) { console.error(failures.join(', ')); process.exit(1); }",
  "console.log('Indicadores de logs OK');"
].join('\n');

writeFileSync(target, `${source}\n${checks}\n`);
try {
  process.stdout.write(
    execFileSync(process.execPath, ['--experimental-strip-types', target], { encoding: 'utf8' })
  );
} catch (error) {
  process.stderr.write(`${error.stdout || ''}${error.stderr || ''}`);
  process.exit(1);
}
