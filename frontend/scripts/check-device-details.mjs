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
  'const ifaces = [',
  "  {device_name:'OLT-PRADO-1', interface_name:'GPON03ONU1', interface_type:'ONU', rx_bps:100, tx_bps:10, ifOperStatus:1},",
  "  {device_name:'OLT-PRADO-1', interface_name:'GPON03ONU2', interface_type:'ONU', rx_bps:200, tx_bps:20, ifOperStatus:1},",
  "  {device_name:'OLT-OTRA', interface_name:'GPON03ONU3', interface_type:'ONU', rx_bps:999, tx_bps:99, ifOperStatus:1}",
  '];',
  'const power = [',
  "  {olt_name:'OLT-PRADO-1', onu_index:'3_1', onu_serial:'HWTC111', pon_port:'GPON0/3', rx_power:-20, tx_power:3, status:3},",
  "  {olt_name:'OLT-PRADO-1', onu_index:'3_2', onu_serial:'HWTC222', pon_port:'GPON0/3', rx_power:-21, tx_power:2, status:3}",
  '];',
  'const clients = [',
  "  {olt_name:'OLT-PRADO-1', onu_index:'3_1', onu_serial:'HWTC111', mac:'AA:BB:CC:00:00:01', estado_onu:3},",
  "  {olt_name:'OLT-PRADO-1', onu_index:'3_2', onu_serial:'HWTC222', mac:'AA:BB:CC:00:00:02', estado_onu:3},",
  "  {olt_name:'OLT-OTRA', onu_index:'3_3', onu_serial:'HWTC999', mac:'FF:FF:FF:00:00:09', estado_onu:3}",
  '];',
  'const groups = groupPons(ifaces, power, clients, "");',
  "check('grupo PON unico', groups.length === 1 && groups[0].pon === 'GPON0/3');",
  "check('rx PON sumado', groups[0].rx_bps === 300 && groups[0].tx_bps === 30);",
  "check('online dos ONUs', groups[0].online === 2);",
  "check('MAC solo de esta OLT', groups[0].onus.every(o => o.macs.every(m => !m.startsWith('FF:'))));",
  "check('busqueda por serial', groupPons(ifaces, power, clients, 'HWTC222')[0].onus.length === 1);",
  'if (failures.length) { console.error(failures.join(", ")); process.exit(1); }',
  "console.log('Columnas de detalle OK');"
].join('\n');

const prelude = [
  'const failures = [];',
  "function check(name, ok) { console.log((ok ? 'PASS ' : 'FAIL ') + name); if (!ok) failures.push(name); }"
].join('\n');

writeFileSync(
  target,
  `${sourceOf('../src/lib/utils/format.ts')}\n${sourceOf('../src/lib/config/deviceColumns.ts')}\n${sourceOf('../src/lib/utils/olt.ts')}\n${prelude}\n${checks}\n`
);
try {
  process.stdout.write(execFileSync(process.execPath, ['--experimental-strip-types', target], { encoding: 'utf8' }));
} catch (error) {
  process.stderr.write(`${error.stdout || ''}${error.stderr || ''}`);
  process.exit(1);
}
