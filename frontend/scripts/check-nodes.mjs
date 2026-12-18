/** Verifica el adapter de /api/nodes/ para las tarjetas de la página Nodos. */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

const tmpDir = '/tmp/opencode';
mkdirSync(tmpDir, { recursive: true });
const target = join(tmpDir, 'agente-monitor-nodes.ts');

let source = readFileSync(new URL('../src/lib/api/adapters.ts', import.meta.url), 'utf8');
const alias = "import { TRAFFIC_MAX_POINTS } from '$lib/config/traffic';";
if (!source.includes(alias)) throw new Error('No se encontró el import de TRAFFIC_MAX_POINTS');
source = source
  .replace(alias, 'const TRAFFIC_MAX_POINTS = 288;')
  .split('\n')
  .filter((line) => !/^import type .* from '\$lib/.test(line))
  .join('\n');

const checks = [
  'const raw = {name:"PRINCIPAL", description:"VIDANET-BACKBONE", status:"online",',
  '  interval_seconds:60, mikrotik_count:6, olt_count:0,',
  '  olts:[{hostname:"OLT-PRADO-1", ip:"172.16.74.10"}]};',
  'const nodes = adaptNodes([raw]);',
  'const wrapped = adaptNodes({data:[raw]});',
  'const failures = [];',
  "function check(name, ok) { console.log((ok ? 'PASS ' : 'FAIL ') + name); if (!ok) failures.push(name); }",
  "check('array directo', nodes.length === 1 && nodes[0].name === 'PRINCIPAL');",
  "check('estado online', nodes[0].status === 'ok');",
  "check('descripcion', nodes[0].description === 'VIDANET-BACKBONE');",
  "check('contadores', nodes[0].mikrotikCount === 6 && nodes[0].oltCount === 0 && nodes[0].intervalSeconds === 60);",
  "check('olt listada', nodes[0].olts.length === 1 && nodes[0].olts[0].ip === '172.16.74.10');",
  "check('payload con data', wrapped.length === 1 && wrapped[0].name === 'PRINCIPAL');",
  'if (failures.length) { console.error(failures.join(", ")); process.exit(1); }',
  "console.log('Adapter de nodos OK');"
].join('\n');

writeFileSync(target, `${source}\n${checks}\n`);
try {
  process.stdout.write(execFileSync(process.execPath, ['--experimental-strip-types', target], { encoding: 'utf8' }));
} catch (error) {
  process.stderr.write(`${error.stdout || ''}${error.stderr || ''}`);
  process.exit(1);
}
