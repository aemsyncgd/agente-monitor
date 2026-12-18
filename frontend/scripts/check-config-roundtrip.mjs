/**
 * Verifica que /api/tv/config hace round-trip a través de los adaptadores de la
 * SPA: sin duplicados, sin truncar interfaces y sin perder los campos WAN.
 * Sin dependencias nuevas: usa el strip-types nativo de Node sobre una copia
 * temporal de adapters.ts con el alias $lib resuelto.
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

const tmpDir = '/tmp/opencode';
mkdirSync(tmpDir, { recursive: true });
const target = join(tmpDir, 'agente-monitor-config-roundtrip.ts');

let source = readFileSync(new URL('../src/lib/api/adapters.ts', import.meta.url), 'utf8');
const alias = "import { TRAFFIC_MAX_POINTS } from '$lib/config/traffic';";
if (!source.includes(alias)) throw new Error('No se encontró el import de TRAFFIC_MAX_POINTS');
source = source.replace(alias, 'const TRAFFIC_MAX_POINTS = 288;');

const checks = [
  "const base = {version:1, updatedAt:'', refreshSeconds:10, thresholds:{}, notifications:{enabled:false},",
  "  tv:{refreshSeconds:10, theme:'dark', showClock:true, columns:2, fontScale:1, hideCursorMs:8000},",
  '  widgets:[], devices:[]};',
  "const payload = {wan1_interface:'WAN_3-CUSTOM', wan2_interface:'WAN_2-CUSTOM',",
  "  wan2_sfp_physical:'SFP-CUSTOM',",
  "  selected_interfaces:['a','b','c','d','e','f','g','h','i','j','k','l','m','n','o'], refresh_seconds:17};",
  'const once = adaptLegacyTvConfig(payload, base);',
  'const twice = adaptLegacyTvConfig(payload, once);',
  'const out = toLegacyTvConfig(twice);',
  'const failures = [];',
  "function check(name, ok) { console.log((ok ? 'PASS ' : 'FAIL ') + name); if (!ok) failures.push(name); }",
  "check('idempotente: 15 widgets tras dos lecturas', twice.widgets.filter(w => w.key.startsWith('interface:')).length === 15);",
  "check('wan1 exacto', out.wan1_interface === payload.wan1_interface);",
  "check('wan2 exacto', out.wan2_interface === payload.wan2_interface);",
  "check('sfp exacto', out.wan2_sfp_physical === payload.wan2_sfp_physical);",
  "check('15 interfaces sin truncar', out.selected_interfaces.length === 15);",
  "check('refresh exacto', out.refresh_seconds === 17);",
  'if (failures.length) { console.error(failures.join(", ")); process.exit(1); }',
  "console.log('Round-trip de configuración OK');"
].join('\n');

writeFileSync(target, `${source}\n${checks}\n`);
try {
  process.stdout.write(execFileSync(process.execPath, ['--experimental-strip-types', target], { encoding: 'utf8' }));
} catch (error) {
  process.stderr.write(`${error.stdout || ''}${error.stderr || ''}`);
  process.exit(1);
}
