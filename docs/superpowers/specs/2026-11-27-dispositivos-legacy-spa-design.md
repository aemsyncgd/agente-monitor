# Port del menú “Dispositivos” del dashboard legacy a la SPA

- Fecha: 2026-11-27
- Estado: aprobado por el usuario (“Adelante, implementa Port completo y fiel como propones”)
- Alcance: `frontend/src` únicamente. No se modifica `src/api/static/index.html` ni archivos ajenos sin commitear.

## Intento y por qué

La SPA SvelteKit ya tiene Resumen, Nodos, MikroTik, OLTs y tráfico por interfaz portados. Falta el menú “Dispositivos”, que hoy solo existe en `src/api/static/index.html`: alta/edición/borrado de MikroTik y OLT con prueba de conexión, listado filtrable, y mapa topológico que muestra ruta al Core e impacto de falla. El objetivo es que un operador pueda hacer exactamente esas tareas en `:5173` sin volver al dashboard clásico en `:8000`.

## Objetivos

1. Lista de equipos con columnas del legacy: Tipo, Hostname, IP, Nodo, Detalles, Estado, Acciones; búsqueda por IP/hostname/nodo/rol/modelo y filtro Todos/MikroTik/OLTs.
2. Alta y edición de MikroTik y OLT con los mismos campos que el legacy, botón “Test” que llama a `/api/devices/test` y muestra los logs coloreados, y borrado con confirmación.
3. Alta/edición/borrado de nodos (el legacy los gestiona en otra pestaña, pero sin ellos no se pueden anexar equipos nuevos; se incluye como acción adicional del menú).
4. Mapa de red “según la configuración”: nodos derivados de `conectado_a`, enlaces virtuales a uplinks externos, leyenda de estados, selección con ruta al Core, impacto de falla y métricas en vivo disponibles.
5. Persistir la pestaña elegida (`Lista`/`Mapa`) en `localStorage`, como hace el legacy.

## No objetivos / anti-objetivos

- No modificar el HTML clásico ni su JavaScript.
- No crear endpoints nuevos ni tocar el backend: ya existen `/api/devices/all`, `/api/devices/test`, `/api/ping/status`, `/api/nodes/` y el CRUD de equipos por nodo.
- No reintroducir credenciales (`X-API-Key`, `Authorization: Bearer`, `X-TV-Token`). Todo pasa por `apiFetch` sin headers.
- No añadir dependencias: `vis-network` no está en `package.json`; el mapa se dibuja con SVG y eventos del navegador.

## Restricciones observadas

- Svelte 5 con sintaxis legacy (`export let`, `on:click`) en el resto de la app; se mantiene ese estilo.
- Los adaptadores actuales (`adaptInventory`) descartan `conectado_a`, `community`, `descripcion` y `pon_count` crudos. Para el mapa y los formularios se necesita una lectura dedicada del inventario crudo.
- `resolveDeviceStatus` del legacy prioriza `status === 'online'` y, si no, usa `/api/ping/status` (`status === 1` ⇒ ping). En la SPA `toHealth` ya normaliza `1`/`online` a `ok`; se replica la precedencia.
- El backend exige `community` no vacío (`min_length=1`), mientras el formulario legacy lo deja opcional. Decisión del implementador: si el usuario deja el campo vacío, enviar `public` para que el alta no falle; se muestra el valor enviado en el resumen del formulario.
- Iconografía y clases: se reutilizan `surface-*`, `emerald-*`, `amber-*`, `red-*`, `indigo-*` y los componentes `SectionHeader`, `StatusPill`, `EmptyState`, `toast`.

## Approaches considerados

1. **Port completo y fiel (elegido).** `/devices` con pestañas `Lista`/`Mapa`, formularios + test + borrado, y mapa SVG interactivo calculado en el cliente desde `nodes`/`mikrotiks`/`olts`. Cumple lo pedido en una entrega, sin backend nuevo ni dependencias. Coste: varios archivos nuevos y un chequeo estático adicional.
2. **CRUD primero, mapa después.** Menos archivos y menos riesgo, pero deja fuera “ver el mapa de red según la configuración”, que es parte explícita del pedido. Descartado.
3. **Embeber el legacy (iframe o montaje de Vue).** Rápido, pero rompe la SPA definitiva, arrastra Vue y dependencias del HTML clásico, y acopla la nueva UI a un archivo que no se debe tocar. Descartado.

El usuario eligió la opción 1.

## Diseño

### Capa de datos (`frontend/src/lib/api/deviceAdmin.ts`)

- `fetchManagedInventory(signal?)`: `Promise<ManagedInventory>`. Consulta en paralelo `/api/devices/all` y `/api/ping/status` con `apiFetch`; conserva los campos crudos del legacy (`node`, `hostname`, `ip`, `community`, `role`, `modelo`, `conectado_a`, `pon_count`, `descripcion`, `status`) y añade `pingOk` calculado del payload de ping. Degrada a listas vacías ante formatos inesperados.
- `testDeviceConnection(kind, form, signal?)`: POST `/api/devices/test` con `{ ip, community, type, hostname }`; devuelve `{ success, logs, details }`.
- `saveManagedDevice(kind, form, editingIp, signal?)`: POST `/api/nodes/{node}/mikrotiks` o `/api/nodes/{node}/olts` para altas; PUT `/api/nodes/mikrotiks/{ip}` o `/api/nodes/olts/{ip}` para ediciones. El IP se bloquea al editar.
- `deleteManagedDevice(kind, ip, signal?)`: DELETE sobre las mismas rutas por IP.
- `saveNodeRecord(form, editingName, signal?)` y `deleteNodeRecord(name, signal?)`: POST/PUT/DELETE `/api/nodes/`.
- Después de cada mutación la página recarga `fetchManagedInventory` y el snapshot para que KPI y tarjetas reflejen el cambio.

### Tipos (`frontend/src/lib/types/index.ts`)

`ManagedDevice`, `ManagedInventory`, `TopologyNode`, `TopologyEdge`, `Topology`, `MapSelection`, `DeviceTestResult`, `MikrotikFormValues`, `OltFormValues`, `NodeFormValues`. Todos opcionales donde el backend puede no entregar el campo.

### Topología pura (`frontend/src/lib/devices/topology.ts`)

Funciones sin efectos laterales, testeables desde un script Node:

- `resolveDeviceStatus(device, pingOk?: boolean)`: `online` / `ping` / `down`.
- `buildTopology(devices)`: crea el nodo `__core__`, un nodo por equipo (`mikrotik:<ip>` / `olt:<ip>`), resuelve `conectado_a` por IP o hostname, crea nodos `ext:<ref>` y enlaces virtuales hacia el Core, deduplica aristas y devuelve `{ nodes, edges, nodesMap }` más el mapa de padres/hijos.
- `computeSelection(topology, id)`: BFS por hijos para `affected` y subida por padres para la `path` hasta `__core__`.
- `impactTextFor(node, affected)`: textos del legacy para Core, externo y equipo gestionado.
- `filterManagedDevices(devices, query, filter)`: misma búsqueda que `filteredDevices` del legacy.
- `mapNodeMetrics(node, snapshot)`: CPU/RAM/Temp/ONUs/RX/TX para OLT y CPU/RAM/RX/TX/Mem libre para MikroTik, usando `formatBps` y `formatTrafficBytes` de `lib/utils/format.ts`.

### Componentes (`frontend/src/lib/components/devices/`)

- `DeviceTable.svelte`: tabla legacy de 7 columnas, badges por tipo/estado y botones Editar/Eliminar.
- `DeviceFormModal.svelte`: un componente parametrizado por `kind` (`mikrotik` | `olt`) con los campos exactos del legacy, validación de IP y requeridos, botón “Test”, logs coloreados según `[OK]` / `STATUS PARCIAL` / `[FAIL]` / `STATUS ERROR`, Cancelar y Guardar.
- `NodeFormModal.svelte`: nombre (bloqueado al editar), descripción e intervalo en segundos (10–3600).
- `NetworkMap.svelte`: SVG con nodos posicionados por profundidad desde el Core, líneas con flecha y trazo discontinuo para enlaces virtuales, arrastre de nodos con pointer events, zoom con rueda, doble clic en el fondo para limpiar selección. Al seleccionar, resalta la ruta en verde, atenúa el resto y muestra el panel lateral del legacy (estado, métricas, ruta, impacto y lista desplegable de afectados). La búsqueda resalta los nodos coincidentes.

### Página (`frontend/src/routes/devices/+page.svelte`)

Toolbar con `Lista`/`Mapa`, buscador, filtro por tipo, botones “MikroTik”, “OLT” y “Nuevo nodo”. `SectionHeader` con totales de equipos/online/offline. Carga inicial con `AbortController`; `refresh()` tras mutaciones; avisos de error con `toast`. La vista se guarda en `localStorage['device_view']`.

### Pruebas

`frontend/scripts/check-devices-admin.mjs`, exponiéndose como `npm run check:devices-admin`. Verifica, con `node --experimental-strip-types` sobre los módulos TS sin imports: deduplicación de aristas, nodo externo y su enlace virtual, ruta al Core,Impacto para Core/externo/equipo, búsqueda por IP/hostname/rol, precedencia `online` sobre ping, y normalización de community vacía a `public`.

## Verificación

1. `npm run check`, `npm run check:config`, `npm run check:traffic`, `npm run check:nodes`, `npm run check:devices`, `npm run check:devices-admin`.
2. Build con `PUBLIC_DEMO_MODE=false PUBLIC_API_BASE_URL=` y reinicio de `agente-monitor-dashboard.service`.
3. Smoke HTTP sin headers en `:8000` y `:5173` (0 respuestas 401) y `grep` sin credenciales en `frontend/src`.
4. `venv/bin/python -m pytest tests/test_auth_noauth.py tests/test_clientes_api.py -q`.
5. Commit solo de archivos propios, registrando los rulings en `.superpowers/sdd/2026-11-27-recuperar-funciones-legacy-spa/progress.md`.

## Decisiones cerradas tras la revisión del diseño

- La página `/devices` se sustituye por la vista `Lista`/`Mapa` del legacy. La grilla compacta `DeviceGrid` sigue viva en la portada (`/`) y sus datos (KPI y tarjetas) no se pierden; “Lista” muestra el inventario gestionado crudo de `/api/devices/all`, que es el que usaba el legacy y aporta `conectado_a`, community y modelo. Coste: se pierde la vista de tarjetas en `/devices`, pero gana las columnas y acciones del legacy.
- El selector de nodo se deshabilita al editar un equipo. El backend no acepta `node` en `MikroTikUpdate`/`OLTUpdate` (el movimiento es otra ruta); habilitarlo haría que el cambio pareciera guardado sin serlo. Coste: para mover un equipo hay que usar la ruta de Movimiento del backend, no portada aquí.
- La normalización de `community` vacía a `public` se aplica también al botón “Test”: `/api/devices/test` exige `community` no vacía y el flujo normal es probar antes de guardar. Coste: la prueba se hace con la comunidad por defecto cuando el usuario dejó el campo en blanco, y los logs lo indican.

## Lo que queda al implementador

- Decisionesvisuales menores (espaciado de modales, grosor de trazos) se resuelven con el estilo ya usado en `nodes/` y `ui/`.
- El layout del mapa es determinista por profundidad en lugar del `barnesHut` de vis-network; es un cambio de implementación, no de funcionalidad, y evita una dependencia nueva.
