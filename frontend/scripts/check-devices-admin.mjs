/** Verifica la topología y los helpers administrativos del menú Dispositivos. */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

const tmpDir = '/tmp/opencode';
mkdirSync(tmpDir, { recursive: true });
const target = join(tmpDir, 'agente-monitor-devices-admin.ts');

const sourceOf = (relative) =>
  readFileSync(new URL(relative, import.meta.url), 'utf8').replace(/^import[\s\S]*?;\s*$/gm, '');

const uiSource = (relative) => {
  try {
    return readFileSync(new URL(relative, import.meta.url), 'utf8');
  } catch {
    return '';
  }
};

const prelude = [
  'const failures = [];',
  "function check(name, ok) { console.log((ok ? 'PASS ' : 'FAIL ') + name); if (!ok) failures.push(name); }"
].join('\n');

const checks = [
  'const devices = [',
  "  {kind:'mikrotik', ip:'10.0.0.1', hostname:'mk1', node:'N1', role:'principal', modelo:'RB5009', conectado_a:''},",
  "  {kind:'mikrotik', ip:'10.0.0.2', hostname:'mk2', node:'N1', role:'distribucion', modelo:'RB5009', conectado_a:'10.0.0.1'},",
  "  {kind:'olt', ip:'10.0.0.3', hostname:'olt1', node:'N1', modelo:'V1600G1', conectado_a:'mk2'},",
  "  {kind:'mikrotik', ip:'10.0.0.4', hostname:'mk3', node:'N1', conectado_a:'203.0.113.9'},",
  "  {kind:'mikrotik', ip:'10.0.0.1', hostname:'mk1', node:'N1', role:'principal', conectado_a:''}",
  '];',
  'const top = buildTopology(devices);',
  "check('core presente', top.nodesMap['__core__'].type === 'core');",
  "check('equipos gestionados', top.nodes.filter(n => ['mikrotik','olt'].includes(n.type)).length === 4);",
  "check('uplink externo', Boolean(top.nodesMap['ext:203.0.113.9']));",
  "check('enlace virtual', top.edges.some(e => e.from === 'ext:203.0.113.9' && e.to === '__core__' && e.virtual));",
  "check('aristas deduplicadas', top.edges.filter(e => e.from === 'mikrotik:10.0.0.1' && e.to === '__core__').length === 1);",
  "check('ruta al core', computeSelection(top, 'olt:10.0.0.3').path.join('>') === 'olt:10.0.0.3>mikrotik:10.0.0.2>mikrotik:10.0.0.1>__core__');",
  "check('afectados por ruta', computeSelection(top, 'mikrotik:10.0.0.1').affected.map(n => n.id).join(',') === 'mikrotik:10.0.0.2,olt:10.0.0.3');",
  "check('selección sin ciclo', computeSelection(top, '__core__').path.length >= 1 && computeSelection(top, 'ext:203.0.113.9').path.includes('__core__'));",
  "check('impacto core', impactTextFor(top.nodesMap['__core__'], []).includes('toda la red'));",
  "check('impacto externo', impactTextFor(top.nodesMap['ext:203.0.113.9'], []).includes('enlace'));",
  "check('impacto equipo', impactTextFor(top.nodesMap['olt:10.0.0.3'], [top.nodesMap['olt:10.0.0.3']]).includes('OLTs'));",
  "check('busqueda por hostname', filterManagedDevices(devices, 'mk2', 'all').length === 1);",
  "check('busqueda por rol', filterManagedDevices(devices, 'distribucion', 'all').map(d => d.ip).join(',') === '10.0.0.2');",
  "check('filtro por tipo', filterManagedDevices(devices, '', 'olt').length === 1);",
  "check('precedencia de estado', resolveDeviceStatus({kind:'mikrotik',ip:'x',hostname:'x',node:'',status:'online'}, false) === 'online' && resolveDeviceStatus({kind:'mikrotik',ip:'x',hostname:'x',node:''}, true) === 'ping' && resolveDeviceStatus({kind:'mikrotik',ip:'x',hostname:'x',node:''}, false) === 'down');",
  "check('layout finito', Object.values(layoutTopology(top)).every(p => Number.isFinite(p.x) && Number.isFinite(p.y)));",
  "check('core arriba', layoutTopology(top)['__core__'].y === 0);",
  "check('profundidad por nivel', (() => { const p = layoutTopology(top); return p['mikrotik:10.0.0.1'].y === -150 && p['ext:203.0.113.9'].y === -150 && p['mikrotik:10.0.0.2'].y === -300 && p['mikrotik:10.0.0.4'].y === -300 && p['olt:10.0.0.3'].y === -450; })());",
  "check('sin metricas para externo', mapNodeMetrics(top.nodesMap['ext:203.0.113.9'], {mikrotiks:[],olts:[]}) === null);",
  "const mkForm = { node:'N1', ip:'10.0.0.1', hostname:'mk1', community:'', role:'principal', modelo:'RB5009', conectado_a:'' };",
  "const oltForm = { node:'N1', ip:'10.0.0.3', hostname:'olt1', community:'', modelo:'V1600G1', pon_count:8, descripcion:'', conectado_a:'mk2' };",
  "check('community vacía', normalizeCommunity('  ') === 'public');",
  "check('community conservada', normalizeCommunity(' privada ') === 'privada');",
  "check('endpoint de alta', deviceEndpoint('mikrotik', mkForm, '').path === '/api/nodes/N1/mikrotiks' && deviceEndpoint('mikrotik', mkForm, '').method === 'POST');",
  "check('endpoint de edición', deviceEndpoint('olt', oltForm, '10.0.0.3').path === '/api/nodes/olts/10.0.0.3' && deviceEndpoint('olt', oltForm, '10.0.0.3').method === 'PUT');",
  "check('payload de prueba', testPayload('olt', oltForm).type === 'olt' && testPayload('olt', oltForm).community === 'public' && testPayload('olt', oltForm).ip === '10.0.0.3');",
  "check('puerto por defecto 161', normalizePort(undefined) === 161 && normalizePort('') === 161 && normalizePort('abc') === 161);",
  "check('puerto válido', normalizePort('1161') === 1161 && normalizePort(2000) === 2000 && normalizePort('0') === 161);",
  "check('payload de prueba con puerto', testPayload('olt', { ...oltForm, snmp_port: 1161 }).snmp_port === 1161);"
].join('\n');

const tableSrc = uiSource('../src/lib/components/devices/DeviceTable.svelte');
const formSrc = uiSource('../src/lib/components/devices/DeviceFormModal.svelte');
const nodeModalSrc = uiSource('../src/lib/components/devices/NodeFormModal.svelte');
const pageSrc = uiSource('../src/routes/devices/+page.svelte');
const mapSrc = uiSource('../src/lib/components/devices/NetworkMap.svelte');

const re = {
  ipDisabled: /<input[\s\S]*?bind:value=\{form\.ip\}[\s\S]*?disabled=\{Boolean\(device\)\}/,
  nodeDisabled: /<select[\s\S]*?bind:value=\{form\.node\}[\s\S]*?disabled=\{Boolean\(device\)\}/,
  nodeNameDisabled: /<input[\s\S]*?bind:value=\{form\.name\}[\s\S]*?disabled=\{Boolean\(node\)\}/,
  cascade: /Se eliminan sus [\s\S]*?MikroTik[\s\S]*?OLT/
};

const uiChecks = [
  `check('tabla con acciones', ${/Editar/.test(tableSrc) && /Eliminar/.test(tableSrc)})`,
  `check('modal con test', ${/testDeviceConnection/.test(formSrc) && /STATUS PARCIAL/.test(formSrc)})`,
  `check('modal con puerto SNMP', ${/Puerto SNMP/.test(formSrc) && /bind:value=\{form\.snmp_port\}/.test(formSrc)})`,
  `check('ip bloqueada al editar', ${re.ipDisabled.test(formSrc)})`,
  `check('nodo bloqueado al editar', ${re.nodeDisabled.test(formSrc)})`,
  `check('modal de nodo', ${/interval_seconds/.test(nodeModalSrc) && re.nodeNameDisabled.test(nodeModalSrc)})`,
  `check('aviso cascada', ${re.cascade.test(pageSrc)})`,
  `check('pestañas', ${/deviceView|view === 'map'|view === 'list'/.test(pageSrc)})`,
  `check('mapa svg', ${/<svg/.test(mapSrc) && /marker-end/.test(mapSrc)})`,
  `check('viewBox dinámico', ${/viewBox="\{bounds/.test(mapSrc) && /Object\.values\(layout\)/.test(mapSrc)})`,
  `check('arrastre y zoom', ${/pointerdown/.test(mapSrc) && /on:wheel/.test(mapSrc)})`,
  `check('doble clic limpia', ${/dblclick/.test(mapSrc) && /onClear/.test(mapSrc)})`,
  `check('panel de impacto', ${/impactText/.test(mapSrc) && /Ver dispositivos afectados/.test(mapSrc)})`
].join('\n');

writeFileSync(
  target,
  `${sourceOf('../src/lib/utils/format.ts')}\n${sourceOf('../src/lib/devices/topology.ts')}\n${sourceOf('../src/lib/api/deviceAdmin.ts')}\n${prelude}\n${checks}\n${uiChecks}\nif (failures.length) { console.error(failures.join(', ')); process.exit(1); }\nconsole.log('Topología de dispositivos OK');\n`
);
try {
  process.stdout.write(execFileSync(process.execPath, ['--experimental-strip-types', target], { encoding: 'utf8' }));
} catch (error) {
  process.stderr.write(`${error.stdout || ''}${error.stderr || ''}`);
  process.exit(1);
}
