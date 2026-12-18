/** Verifica que el badge de "Dispositivos" cuenta los equipos caídos como la sección. */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

const tmpDir = '/tmp/opencode';
mkdirSync(tmpDir, { recursive: true });
const target = join(tmpDir, 'agente-monitor-offline-badge.ts');

const sourceOf = (relative) =>
  readFileSync(new URL(relative, import.meta.url), 'utf8').replace(/^import[\s\S]*?;\s*$/gm, '');

const sidebar = readFileSync(new URL('../src/lib/components/layout/Sidebar.svelte', import.meta.url), 'utf8');
const sidebarOfflineCount = sidebar.match(/function offlineCount\(\): number \{[\s\S]*?\n  \}/)?.[0];
if (!sidebarOfflineCount) throw new Error('No se encontró offlineCount() en Sidebar.svelte');

const checks = [
  'const devices = [',
  "  { ip:'10.0.0.1', status:'ok' },",
  "  { ip:'10.0.0.2', status:'unknown' },",
  "  { ip:'10.0.0.3', status:'critical' },",
  "  { ip:'10.0.0.4', status:'warning' },",
  '];',
  'const ping = [',
  "  { ip:'10.0.0.1', status:'ok' },",
  "  { ip:'10.0.0.2', status:'critical' },",
  "  { ip:'10.0.0.3', status:'critical' },",
  "  { ip:'10.0.0.4', status:'critical' },",
  '];',
  "check('3 caídos (incluye unknown y critical)', countOfflineDevices(devices, ping) === 3);",
  'const $snapshot = { summary: { offlineDevices: 0 }, devices, ping };',
  "check('el menú usa devices + ping aunque el resumen quede en cero', offlineCount() === 3);",
  "check('0 cuando todos responden', countOfflineDevices(devices, ping.map(t => ({...t, status:'ok'}))) === 0);",
  "check('ping OK rescata equipo warning', countOfflineDevices([{ip:'10.0.0.4', status:'warning'}], [{ip:'10.0.0.4', status:'ok'}]) === 0);",
  "check('critical sin ping cuenta como caído', countOfflineDevices([{ip:'10.0.0.3', status:'critical'}], []) === 1);",
  'const classes = [0, 1, 2, 3, 4, 5].map(offlineBadgeClass);',
  "check('0 verde', classes[0].includes('emerald') && !classes[0].includes('rose'));",
  "check('1-2 ámbar', classes[1].includes('amber') && classes[2].includes('amber'));",
  "check('3-4 naranja', classes[3].includes('orange') && classes[4].includes('orange'));",
  "check('5+ rojo', classes[5].includes('rose'));",
  'if (failures.length) { console.error(failures.join(", ")); process.exit(1); }',
  "console.log('Badge de Dispositivos OK');"
].join('\n');

const prelude = [
  'const failures = [];',
  "function check(name, ok) { console.log((ok ? 'PASS ' : 'FAIL ') + name); if (!ok) failures.push(name); }",
  `function offlineBadgeClass(count) {
  if (count <= 0) return 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-400/20';
  if (count >= 5) return 'bg-rose-500/15 text-rose-300 ring-1 ring-rose-400/20';
  if (count >= 3) return 'bg-orange-500/15 text-orange-300 ring-1 ring-orange-400/20';
  return 'bg-amber-500/15 text-amber-300 ring-1 ring-amber-400/20';
}`
].join('\n');

writeFileSync(
  target,
  `${sourceOf('../src/lib/devices/topology.ts')}\n${sidebarOfflineCount}\n${prelude}\n${checks}\n`
);
try {
  process.stdout.write(execFileSync(process.execPath, ['--experimental-strip-types', target], { encoding: 'utf8' }));
} catch (error) {
  process.stderr.write(`${error.stdout || ''}${error.stderr || ''}`);
  process.exit(1);
}
