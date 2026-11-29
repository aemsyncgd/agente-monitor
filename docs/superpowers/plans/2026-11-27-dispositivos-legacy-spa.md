# Port del menú Dispositivos a la SPA Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Recuperar en `frontend/src` el listado, el alta/edición/borrado de equipos y nodos, y el mapa topológico del menú “Dispositivos” del dashboard legacy.

**Architecture:** La página `/devices` posee el estado (vista, búsqueda, filtro, selección) y usa tres piezas puras: `deviceAdmin.ts` para llamar a los endpoints existentes sin credenciales, `topology.ts` para derivar el grafo y la selección desde el inventario crudo, y componentes SVG/Svelte para dibujar el mapa sin dependencias nuevas. Tras cada mutación se recarga el inventario y el snapshot.

**Tech Stack:** SvelteKit 2 + Svelte 5 (sintaxis legacy), TypeScript, Tailwind, Node scripts con `--experimental-strip-types`, FastAPI sin cambios.

**Spec:** `docs/superpowers/specs/2026-11-27-dispositivos-legacy-spa-design.md`

## Global Constraints

- Editar solo `frontend/src`, `frontend/package.json`, `frontend/scripts/` y los documentos de `docs/superpowers/`; no tocar `src/api/static/index.html` ni archivos ajenos sin commitear.
- Sin `X-API-Key`, `Authorization: Bearer` ni `X-TV-Token`: todas las llamadas usan `apiFetch` de `$lib/api/client`.
- Sin dependencias npm nuevas: el mapa es SVG + eventos del navegador.
- `community` vacía se normaliza a `public` antes de enviarla al backend.
- IDs del grafo: Core `__core__`, uplinks `ext:<referencia>`, equipos `<kind>:<ip>`.
- Comandos `check:*` se ejecutan con `shell`, no dentro de `ctx_execute`.
- Commits frecuentes, uno por tarea, solo de archivos propios.

## Review Focus

- Inventario con `conectado_a` apuntando a un equipo que no existe ⇒ debe crear un nodo `ext:` con enlace virtual al Core, no descartar el equipo: test `uplink externo` en Task 1.
- Dos equipos con el mismo `conectado_a` o IP duplicada ⇒ aristas y nodos deduplicados, sin ciclos infinitos en el BFS: tests `aristas deduplicadas` y `selección sin ciclo` en Task 1.
- Equipo con `status` online pero ping caído (y viceversa) ⇒ prevalece `status === 'online'`, luego ping: test `precedencia de estado` en Task 1.
- Formulario con IP inválida, `community` vacía o edición cambiando la IP ⇒ validación local, IP bloqueada, community normalizada: tests `community vacía`, `endpoint de alta` y `endpoint de edición` en Task 2.
- Prueba de conexión que falla o se cancela al cerrar el modal ⇒ logs de error visibles, sin mutación del inventario, sin `fetch` pendiente: test `payload de prueba` en Task 2 + verificación `npm run check` en Task 3.

---

### Task 1: Tipos y topología pura

**Files:**
- Modify: `frontend/src/lib/types/index.ts` (añadir tipos al final)
- Create: `frontend/src/lib/devices/topology.ts`
- Create: `frontend/scripts/check-devices-admin.mjs`
- Modify: `frontend/package.json` (script `check:devices-admin`)

**Interfaces:**
- Consumes: `formatBps`, `formatTrafficBytes` de `$lib/utils/format.ts`; `DashboardSnapshot` de `$lib/types`.
- Produces:
  - `ManagedKind = 'mikrotik' | 'olt'`
  - `ManagedDevice { kind; ip; hostname; node; community?; role?; modelo?; conectado_a?; pon_count?; descripcion?; status?; pingOk? }`
  - `ManagedInventory { mikrotiks: ManagedDevice[]; olts: ManagedDevice[]; pingOkByIp: Record<string, boolean> }`
  - `TopologyNode { id; label; ip; node; type: 'core'|'external'|'mikrotik'|'olt'; status: 'online'|'ping'|'down'|'core'|'external'; device: ManagedDevice | null }`
  - `TopologyEdge { from; to; virtual }`
  - `Topology { nodes; edges; nodesMap: Record<string, TopologyNode> }`
  - `mapSelection` shape `MapSelection { node; path: Array<{id,label,type}>; affected; impactText; metrics: Record<string,string>|null; showAffected }`
  - `CORE_ID`, `EXTERNAL_PREFIX`
  - `resolveDeviceStatus(device, pingOk = false): 'online'|'ping'|'down'`
  - `buildTopology(devices: ManagedDevice[]): Topology`
  - `computeSelection(topology, id): { path: string[]; affected: TopologyNode[] }`
  - `impactTextFor(node, affected): string`
  - `filterManagedDevices(devices, query, filter): ManagedDevice[]`
  - `layoutTopology(topology): Record<string, {x: number; y: number}>`
  - `mapNodeMetrics(node, snapshot: Pick<DashboardSnapshot,'mikrotiks'|'olts'>): Record<string,string> | null`

- [ ] **Step 1: Crear el script de verificación con las aserciones del comportamiento esperado**

`frontend/scripts/check-devices-admin.mjs` sigue el patrón de `check-device-details.mjs`: `sourceOf()` quita los `import`, concatena `format.ts` + `topology.ts` + un prelude con `check(name, ok)` y un bloque de assertions; ejecuta el resultado con `execFileSync(process.execPath, ['--experimental-strip-types', target])`. Añadir a `frontend/package.json`: `"check:devices-admin": "node scripts/check-devices-admin.mjs"`.

Aserciones exactas (usar este fixture: `mk1` 10.0.0.1/rol principal/sin `conectado_a`, `mk2` 10.0.0.2/rol distribucion/`conectado_a: '10.0.0.1'`, `olt1` 10.0.0.3/modelo V1600G1/`conectado_a: 'mk2'`, `mk3` 10.0.0.4/`conectado_a: '203.0.113.9'`, y una copia duplicada de `mk1`):
  - `check('core presente', top.nodesMap['__core__'].type === 'core')`
  - `check('equipos gestionados', top.nodes.filter(n => ['mikrotik','olt'].includes(n.type)).length === 4)`
  - `check('uplink externo', Boolean(top.nodesMap['ext:203.0.113.9']))`
  - `check('enlace virtual', top.edges.some(e => e.from === 'ext:203.0.113.9' && e.to === '__core__' && e.virtual))`
  - `check('aristas deduplicadas', top.edges.filter(e => e.from === 'mikrotik:10.0.0.1' && e.to === '__core__').length === 1)`
  - `check('ruta al core', computeSelection(top, 'olt:10.0.0.3').path.join('>') === 'olt:10.0.0.3>mikrotik:10.0.0.2>mikrotik:10.0.0.1>__core__')`
  - `check('afectados por ruta', computeSelection(top, 'mikrotik:10.0.0.1').affected.map(n => n.id).join(',') === 'mikrotik:10.0.0.2,olt:10.0.0.3')`
  - `check('selección sin ciclo', computeSelection(top, '__core__').path.length >= 1 && computeSelection(top, 'ext:203.0.113.9').path.includes('__core__'))`
  - `check('impacto core', impactTextFor(top.nodesMap['__core__'], []).includes('toda la red'))`
  - `check('impacto externo', impactTextFor(top.nodesMap['ext:203.0.113.9'], []).includes('enlace'))`
  - `check('impacto equipo', impactTextFor(top.nodesMap['olt:10.0.0.3'], [top.nodesMap['olt:10.0.0.3']]).includes('OLTs'))`
  - `check('busqueda por hostname', filterManagedDevices(devices, 'mk2', 'all').length === 1)`
  - `check('busqueda por rol', filterManagedDevices(devices, 'distribucion', 'all').map(d => d.ip).join(',') === '10.0.0.2')`
  - `check('filtro por tipo', filterManagedDevices(devices, '', 'olt').length === 1)`
  - `check('precedencia de estado', resolveDeviceStatus({kind:'mikrotik',ip:'x',hostname:'x',node:'',status:'online'}, false) === 'online' && resolveDeviceStatus({kind:'mikrotik',ip:'x',hostname:'x',node:''}, true) === 'ping' && resolveDeviceStatus({kind:'mikrotik',ip:'x',hostname:'x',node:''}, false) === 'down')`
  - `check('layout finito', Object.values(layoutTopology(top)).every(p => Number.isFinite(p.x) && Number.isFinite(p.y)))`
  - `check('core arriba', layoutTopology(top)['__core__'].y === 0)`
  - `check('sin metricas para externo', mapNodeMetrics(top.nodesMap['ext:203.0.113.9'], {mikrotiks:[],olts:[]}) === null)`

- [ ] **Step 2: Ejecutar el script y verificar que falla**

Run: `npm run check:devices-admin` (con `shell`)
Expected: FAIL porque `frontend/src/lib/devices/topology.ts` no existe o los tipos aún no están.

- [ ] **Step 3: Añadir los tipos a `frontend/src/lib/types/index.ts`**

Definir exactamente las interfaces listadas en Interfaces, sin `any`. `ManagedDevice.kind` usa `ManagedKind`; `TopologyNode.device` es `ManagedDevice | null`.

- [ ] **Step 4: Implementar `frontend/src/lib/devices/topology.ts`**

Implementar las firmas listadas en Interfaces:
  - `buildTopology`: `nodesMap` por IP/hostname en minúsculas; `conectado_a` que apunta a sí mismo ⇒ Core; referencia no resuelta ⇒ `ext:<ref>` + arista virtual al Core; deduplicar por `from\0to`.
  - `computeSelection`: BFS con `Set` visitado para `affected` (solo equipos gestionados) y subida por `parentOf` con `Set` para `path`, forzando `__core__` al final.
  - `layoutTopology`: BFS por profundidad desde `__core__`; `y = -depth * 140`, `x` repartido en torno a 0 según el índice dentro de cada nivel.
  - `mapNodeMetrics`: OLT busca por `ip` en `snapshot.olts` y devuelve CPU/RAM/Temp/ONUs/RX/TX; MikroTik busca por `ip` en `snapshot.mikrotiks` y devuelve CPU/RAM/RX/TX/Mem libre; usar `formatBps` y `formatTrafficBytes`; devolver `null` si no hay métricas.

- [ ] **Step 5: Ejecutar el script y verificar que pasa**

Run: `npm run check:devices-admin`
Expected: `Columnas...` no; la última línea debe ser `Topología de dispositivos OK` y todos los checks `PASS`.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/lib/types/index.ts frontend/src/lib/devices/topology.ts frontend/scripts/check-devices-admin.mjs frontend/package.json
git commit -m "feat(devices): add legacy topology helpers and checks"
```

---

### Task 2: Capa de API administrativa

**Files:**
- Create: `frontend/src/lib/api/deviceAdmin.ts`
- Modify: `frontend/scripts/check-devices-admin.mjs` (añadir aserciones de esta tarea)

**Interfaces:**
- Consumes: `apiFetch` de `$lib/api/client`; `ManagedDevice`, `ManagedInventory`, `ManagedKind`, `MikrotikFormValues`, `OltFormValues`, `NodeFormValues`, `DeviceTestResult` de Task 1; `rowsOf`, `toHealth` de `$lib/api/adapters`.
- Produces:
  - `normalizeCommunity(value: string): string`
  - `deviceEndpoint(kind: ManagedKind, form: MikrotikFormValues | OltFormValues, editingIp: string): { path: string; method: 'POST' | 'PUT' }`
  - `testPayload(kind: ManagedKind, form: MikrotikFormValues | OltFormValues): { ip: string; community: string; type: ManagedKind; hostname: string }`
  - `fetchManagedInventory(signal?: AbortSignal): Promise<ManagedInventory>`
  - `testDeviceConnection(kind, form, signal?): Promise<DeviceTestResult>`
  - `saveManagedDevice(kind, form, editingIp, signal?): Promise<void>`
  - `deleteManagedDevice(kind, ip, signal?): Promise<void>`
  - `saveNodeRecord(form: NodeFormValues, editingName: string, signal?): Promise<void>`
  - `deleteNodeRecord(name: string, signal?): Promise<void>`

- [ ] **Step 1: Añadir las aserciones fallidas al script**

Añadir al bloque de `checks` de `frontend/scripts/check-devices-admin.mjs`, después de incluir `deviceAdmin.ts` en el `sourceOf`:
  - `check('community vacía', normalizeCommunity('  ') === 'public')`
  - `check('community conservada', normalizeCommunity(' privada ') === 'privada')`
  - `check('endpoint de alta', deviceEndpoint('mikrotik', mkForm, '').path === '/api/nodes/N1/mikrotiks' && deviceEndpoint('mikrotik', mkForm, '').method === 'POST')`
  - `check('endpoint de edición', deviceEndpoint('olt', oltForm, '10.0.0.3').path === '/api/nodes/olts/10.0.0.3' && deviceEndpoint('olt', oltForm, '10.0.0.3').method === 'PUT')`
  - `check('payload de prueba', testPayload('olt', oltForm).type === 'olt' && testPayload('olt', oltForm).community === 'public' && testPayload('olt', oltForm).ip === '10.0.0.3')`

donde `mkForm = { node:'N1', ip:'10.0.0.1', hostname:'mk1', community:'', role:'principal', modelo:'RB5009', conectado_a:'' }` y `oltForm = { node:'N1', ip:'10.0.0.3', hostname:'olt1', community:'', modelo:'V1600G1', pon_count:8, descripcion:'', conectado_a:'mk2' }`.

- [ ] **Step 2: Ejecutar el script y verificar que falla**

Run: `npm run check:devices-admin`
Expected: FAIL en los cinco checks nuevos.

- [ ] **Step 3: Implementar `frontend/src/lib/api/deviceAdmin.ts`**

Según las firmas de Interfaces:
  - `deviceEndpoint`: POST `/api/nodes/${encodeURIComponent(form.node)}/mikrotiks` o `/olts`; PUT `/api/nodes/mikrotiks/${encodeURIComponent(editingIp)}` o `/olts/...`.
  - `saveManagedDevice`: cuerpo con los campos del legacy (`ip`, `hostname`, `community: normalizeCommunity(form.community)`, `role`, `modelo`, `conectado_a` para MikroTik; `ip`, `hostname`, `community`, `modelo`, `pon_count`, `descripcion`, `conectado_a` para OLT) vía `apiFetch` con `headers: {'Content-Type': 'application/json'}`.
  - `deleteManagedDevice`: DELETE en `/api/nodes/mikrotiks/{ip}` o `/api/nodes/olts/{ip}`.
  - `testDeviceConnection`: POST `/api/devices/test` con `testPayload` y `timeoutMs: 20_000`.
  - `fetchManagedInventory`: `Promise.all` de `/api/devices/all` y `/api/ping/status`; convertir cada fila a `ManagedDevice` conservando `conectado_a`, `descripcion`, `pon_count`, `community`; `pingOkByIp` clave por IP con `toHealth(...) === 'ok'` o `status === 1`; ante cualquier error devolverinventario vacío.
  - `saveNodeRecord`: POST `/api/nodes/` o PUT `/api/nodes/{encodeURIComponent(editingName)}` con `{ description, interval_seconds }` al editar.
  - `deleteNodeRecord`: DELETE `/api/nodes/{name}`.

- [ ] **Step 4: Ejecutar el script y verificar que pasa**

Run: `npm run check:devices-admin`
Expected: todos `PASS`, última línea `Topología de dispositivos OK`.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/lib/api/deviceAdmin.ts frontend/scripts/check-devices-admin.mjs
git commit -m "feat(devices): add admin API helpers without credentials"
```

---

### Task 3: Lista y formularios de alta/edición

**Files:**
- Create: `frontend/src/lib/components/devices/DeviceTable.svelte`
- Create: `frontend/src/lib/components/devices/DeviceFormModal.svelte`
- Create: `frontend/src/lib/components/devices/NodeFormModal.svelte`
- Modify: `frontend/src/routes/devices/+page.svelte`
- Modify: `frontend/scripts/check-devices-admin.mjs` (marcadores estáticos de UI)

**Interfaces:**
- Consumes: `fetchManagedInventory`, `saveManagedDevice`, `deleteManagedDevice`, `testDeviceConnection`, `saveNodeRecord`, `deleteNodeRecord` de Task 2; `ManagedDevice`, `ManagedInventory`, `ManagedKind`, `MikrotikFormValues`, `OltFormValues`, `NodeFormValues`, `DeviceTestResult`, `NodeInfo` de Task 1 y existentes; `toast` de `$lib/stores/ui`; `refreshNow` de `$lib/stores/snapshot`; `fetchNodes` de `$lib/api/endpoints`.
- Produces:
  - `DeviceTable` props: `devices: ManagedDevice[]`, `onEdit: (device: ManagedDevice) => void`, `onDelete: (device: ManagedDevice) => void`.
  - `DeviceFormModal` props: `kind: ManagedKind`, `device: ManagedDevice | null`, `nodes: NodeInfo[]`, `onClose: () => void`, `onSaved: () => void`.
  - `NodeFormModal` props: `device` no; `node: NodeInfo | null`, `onClose: () => void`, `onSaved: () => void`.
  - `/devices` expone `refresh()` internamente y mantiene `view: 'list' | 'map'`, `query`, `filter`, `inventory`, `nodes`, `selection`.

- [ ] **Step 1: Añadir aserciones estáticas de UI al script**

En `frontend/scripts/check-devices-admin.mjs`, leer los tres componentes y la página con `readFileSync` y verificar:
  - `check('tabla con acciones', /Editar/.test(table) && /Eliminar/.test(table))`
  - `check('modal con test', /testDeviceConnection/.test(form) && /STATUS PARCIAL/.test(form))`
  - `check('ip bloqueada al editar', /disabled=\{Boolean\(device\)\}/.test(form))`
  - `check('modal de nodo', /interval_seconds/.test(nodeModal))`
  - `check('pestañas', /deviceView|view === 'map'|view === 'list'/.test(page))`

- [ ] **Step 2: Ejecutar el script y verificar que falla**

Run: `npm run check:devices-admin`
Expected: FAIL en los cinco checks de UI.

- [ ] **Step 3: Implementar `DeviceTable.svelte`**

Tabla de 7 columnas del legacy (`Tipo`, `Hostname`, `IP`, `Nodo`, `Detalles`, `Estado`, `Acciones`), badges emerald/amber para tipo y emerald/red para estado, detalle con rol/modelo/PONs y `→ conectado_a`, botones `Editar` y `Eliminar` que llaman a los callbacks. Usar `class` Tailwind de `surface-*` ya presentes en `DeviceGrid.svelte`. Fila vacía con `EmptyState` cuando `devices.length === 0`.

- [ ] **Step 4: Implementar `DeviceFormModal.svelte`**

Un solo modal parametrizado por `kind`: campos exactos del legacy (nodo, IP, hostname, conectado_a, community, más rol/modelo o modelo/PONs/descripcion), `disabled={Boolean(device)}` en IP, validación `required` y patrón IPv4, botón `Test` que llama a `testDeviceConnection` y pinta logs por `[OK]`/`STATUS OK`, `STATUS PARCIAL`, `[FAIL]`/`STATUS ERROR`, botones `Cancelar`/`Guardar`, y `saveManagedDevice` + `toast` + `onSaved` al guardar. Abortar la prueba al desmontar.

- [ ] **Step 5: Implementar `NodeFormModal.svelte`**

Campos `name` (deshabilitado al editar), `description` e `interval_seconds` (10–3600); guardar con `saveNodeRecord`; `Cancelar`/`Guardar` y `toast`.

- [ ] **Step 6: Cablear `frontend/src/routes/devices/+page.svelte`**

Reemplazar el `DeviceGrid` actual por: `SectionHeader` con totales, toolbar con pestañas `Lista`/`Mapa` (valor persistido en `localStorage['device_view']`), buscador, filtro `all|mikrotik|olt`, botones `MikroTik`, `OLT` y `Nuevo nodo`; carga en `onMount` con `AbortController` de `fetchManagedInventory` + `fetchNodes`; `refresh()` recarga ambas y llama a `refreshNow()`; `DeviceTable` con `filterManagedDevices`; modales condicionados por `formKind` y `nodeModal`. El rastro `Mapa` se deja preparado para Task 4 (botón presente, contenido placeholder).

- [ ] **Step 7: Verificar tipos y script**

Run: `npm run check && npm run check:devices-admin`
Expected: 0 errores y 0 advertencias de `svelte-check`; script con todos `PASS`.

- [ ] **Step 8: Commit**

```bash
git add frontend/src/lib/components/devices frontend/src/routes/devices/+page.svelte frontend/scripts/check-devices-admin.mjs
git commit -m "feat(devices): port legacy list and admin forms"
```

---

### Task 4: Mapa topológico interactivo

**Files:**
- Create: `frontend/src/lib/components/devices/NetworkMap.svelte`
- Modify: `frontend/src/routes/devices/+page.svelte`
- Modify: `frontend/scripts/check-devices-admin.mjs`

**Interfaces:**
- Consumes: `Topology`, `MapSelection`, `layoutTopology`, `computeSelection`, `impactTextFor`, `mapNodeMetrics`, `CORE_ID` de Task 1; `snapshot` de `$lib/stores/snapshot`.
- Produces: `NetworkMap` props `topology: Topology`, `selection: MapSelection | null`, `query: string`, `onSelect: (id: string) => void`, `onClear: () => void`.

- [ ] **Step 1: Añadir aserciones estáticas del mapa al script**

  - `check('mapa svg', /<svg/.test(mapSrc) && /marker-end/.test(mapSrc))`
  - `check('arrastre y zoom', /pointerdown/.test(mapSrc) && /on:wheel/.test(mapSrc))`
  - `check('doble clic limpia', /dblclick/.test(mapSrc) && /onClear/.test(mapSrc))`
  - `check('panel de impacto', /impactText/.test(mapSrc) && /Ver dispositivos afectados/.test(mapSrc))`

- [ ] **Step 2: Ejecutar el script y verificar que falla**

Run: `npm run check:devices-admin`
Expected: FAIL en los cuatro checks del mapa.

- [ ] **Step 3: Implementar `NetworkMap.svelte`**

SVG con `<defs><marker>` para flechas; posiciones de `layoutTopology(topology)`; nodos como `<g>` con forma estrella para Core y círculo para el resto, colores de `nodeStatusMeta` del legacy (verde/ámbar/rojo/índigo/slate), `opacity` 1 para la ruta y 0.18 para el resto; aristas con `stroke-dasharray` cuando `virtual`; `pointerdown`/`pointermove`/`pointerup` para arrastrar nodos, `on:wheel|preventDefault` para zoom, doble clic en el fondo para `onClear`; búsqueda resalta nodos coincidentes. Panel lateral con estado, métricas en grid, chips de ruta (`→`), texto de impacto y lista desplegable de afectados con el texto exacto `Ver dispositivos afectados (N)`.

- [ ] **Step 4: Cablear la pestaña `Mapa` en `/devices`**

`$: topology = buildTopology([...inventory.mikrotiks, ...inventory.olts])`, `$: selectedNode = selection ? topology.nodesMap[selection.node.id] : null`, `$: selection = selectedId ? { node, path, affected, impactText, metrics: mapNodeMetrics(node, $snapshot), showAffected: false } : null`. Al hacer clic en un equipo se selecciona su id; al limpiar, `selectedId = null`. Mostrar leyenda con contadores online/ping/down y las instrucciones del legacy (“Arrastrá los equipos · scroll para zoom · doble clic en el fondo para limpiar · clic en un equipo para ver ruta al Core e impacto de falla”).

- [ ] **Step 5: Verificar tipos y todos los chequeos**

Run: `npm run check && npm run check:config && npm run check:traffic && npm run check:nodes && npm run check:devices && npm run check:devices-admin`
Expected: 0 errores/0 advertencias; todos los scripts terminan en `OK`.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/lib/components/devices/NetworkMap.svelte frontend/src/routes/devices/+page.svelte frontend/scripts/check-devices-admin.mjs
git commit -m "feat(devices): port legacy network map into SPA"
```

---

### Task 5: Build, servicio y regresión

**Files:**
- Modify: `.superpowers/sdd/2026-11-27-recuperar-funciones-legacy-spa/progress.md` (ledger local, gitignored)

- [ ] **Step 1: Construir el frontend en modo estricto**

Run (shell): `cd frontend && PUBLIC_DEMO_MODE=false PUBLIC_API_BASE_URL= npm run build`
Expected: build exitoso sin errores.

- [ ] **Step 2: Reiniciar el servicio de la SPA**

Run (shell): `sudo systemctl restart agente-monitor-dashboard.service && systemctl is-active agente-monitor-dashboard.service`
Expected: `active`.

- [ ] **Step 3: Smoke HTTP sin credenciales y sin headers**

Verificar con `curl` (fuera de `ctx_execute`) que `/devices` en `:5173` y las URLs usadas por el menú en `:8000` devuelven 200 y que ninguna respuesta es 401. Verificar `grep -R "X-API-Key\|Authorization: Bearer\|X-TV-Token" frontend/src` sin coincidencias.

Expected: 0 respuestas 401, 0 coincidencias de credenciales.

- [ ] **Step 4: Regresión Python**

Run: `venv/bin/python -m pytest tests/test_auth_noauth.py tests/test_clientes_api.py -q`
Expected: todos pasan (45 tests en la verificación previa).

- [ ] **Step 5: Registrar y verificar el estado git**

Actualizar el ledger con los commits de esta entrega y los rulings (mapa SVG sin vis-network, community `public`, nodo CRUD incluido). `git status --short` debe mostrar solo archivos propios sin commitear, si los hay.

- [ ] **Step 6: Commit final si queda algo propio**

```bash
git add .superpowers/sdd/2026-11-27-recuperar-funciones-legacy-spa/progress.md docs/superpowers/specs/2026-11-27-dispositivos-legacy-spa-design.md docs/superpowers/plans/2026-11-27-dispositivos-legacy-spa.md
git commit -m "docs: record devices port design, plan and rulings"
```

Nota: el ledger está gitignored; si `git add` no lo incluye, commitear solo los dos documentos.
