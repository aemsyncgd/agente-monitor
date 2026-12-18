/**
 * Verifica la separación de la página Logs: los eventos de ONU y de sesión
 * PPPoE (autenticación fallida, conexión, cierre) son de clientes; netwatch,
 * enlaces y administración del router siguen siendo de equipos.
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

const tmpDir = '/tmp/opencode';
mkdirSync(tmpDir, { recursive: true });
const target = join(tmpDir, 'agente-monitor-logs.ts');

let source = readFileSync(new URL('../src/lib/api/adapters.ts', import.meta.url), 'utf8');
const alias = "import { TRAFFIC_MAX_POINTS } from '$lib/config/traffic';";
if (!source.includes(alias)) throw new Error('No se encontró el import de TRAFFIC_MAX_POINTS');
source = source
  .replace(alias, 'const TRAFFIC_MAX_POINTS = 288;')
  .split('\n')
  .filter((line) => !/^import type .* from '\$lib/.test(line))
  .join('\n');

const checks = [
  'const base = {key:"k",sev:"high",device:"172.16.126.1",group:"mikrotik",count:1,last_seen:"2026-12-02T12:00:00"};',
  'const rows = { events: [',
  '  {...base, type:"auth_fail", title:"Fallo de autenticación PPPoE", subject:"PENGCONGC1", sample:"<0693>: user PENGCONGC1 authentication failed"},',
  '  {...base, type:"pppoe_conn", title:"Sesión PPPoE establecida", sample:"PPPoE connection established from 4C:D7:C8:E6:49:15"},',
  '  {...base, type:"dying_gasp", group:"olt", title:"Corte de energía en ONU (Dying Gasp)", pon_port:"GPON0/1", sample:"ONU Dying Gasp"},',
  '  {...base, type:"bip8", group:"olt", title:"Errores BIP8 en ONU", sample:"ONU BIP8 ERR value 62"},',
  '  {...base, type:"netwatch_down", title:"Host sin respuesta (netwatch)", sample:"event down [ type: simple, host: 10.0.2.16 ]"},',
  '  {...base, type:"login", title:"Inicio de sesión en el equipo", tag:"pppoe,ppp,info,account", sample:"VN27493634-1 logged in, 10.0.2.30 from 4C:46:D1:E3:EC:B2"},',
  '  {...base, type:"login", title:"Inicio de sesión en el equipo", tag:"system,info,account", sample:"user czwisp logged in via api"},',
  '  {...base, type:"generic", title:"Evento de 172.16.126.1", sample:"PPPoE connection from 4C:46:D1:E3:EC:B2 was already active - closing previous one"},',
  ']};',
  'const equipment = adaptSyslogEvents(rows);',
  'const clients = adaptClientLogEventsFromSyslog(rows);',
  'const failures = [];',
  "function check(name, ok) { console.log((ok ? 'PASS ' : 'FAIL ') + name); if (!ok) failures.push(name); }",
  "check('auth_fail es cliente PPPoE', clients.some(c => c.type === 'auth_fail' && c.category === 'PPPoE'));",
  "check('pppoe_conn es cliente PPPoE', clients.some(c => c.type === 'pppoe_conn' && c.category === 'PPPoE'));",
  "check('dying_gasp es cliente ONU', clients.some(c => c.type === 'dying_gasp' && c.category === 'ONU'));",
  "check('bip8 es cliente ONU', clients.some(c => c.type === 'bip8' && c.category === 'ONU'));",
  "check('login PPPoE es cliente', clients.some(c => c.type === 'login' && c.category === 'PPPoE'));",
  "check('generic PPPoE es cliente', clients.some(c => c.type === 'generic' && c.category === 'PPPoE'));",
  "check('login admin sigue en equipos', equipment.some(e => e.type === 'login' && e.sample.includes('czwisp')));",
  "check('netwatch sigue en equipos', equipment.some(e => e.type === 'netwatch_down'));",
  "check('equipos no tiene auth_fail', !equipment.some(e => e.type === 'auth_fail'));",
  "check('equipos no tiene eventos ONU', !equipment.some(e => e.type === 'dying_gasp' || e.type === 'bip8'));",
  "if (failures.length) { console.error(failures.join(', ')); process.exit(1); }",
  "console.log('Clasificación de logs OK');"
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
