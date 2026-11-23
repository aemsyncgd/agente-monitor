# Diseño: Incidencias que dicen la verdad y una ficha de cliente que siempre se completa

- Fecha: 2026-11-17
- Estado: propuesto (pendiente de aprobación)
- Alcance: dos frentes acoplados — (A) Incidencias con conteo, detalle, retención y persistencia reales; (B) unificación de fuentes para que la ficha de cliente se complete siempre y el sistema correlacione de verdad.

---

## 0. Resumen ejecutivo

El problema de la ficha vacía **no es un fallo de consulta a CZWisp ni un caso aislado**. Entre el 3 y el 7 de noviembre el sistema pasó de tener **79 % de clientes emparejados a 0 %** y desde entonces escribe cada 15 minutos una ficha vacía encima de la anterior. La base de Redis hoy tiene **3.376 fichas, ninguna con nombre**. Toda la información de clientes sigue existiendo en InfluxDB (bucket con retención infinita): hay **2.235 seriales con nombre** en los últimos 45 días y **4,4 millones de puntos** con nombre no vacío. El sistema no la perdió: **dejó de mirarla**.

La causa es una cadena de cuatro decisiones que se combinan mal:

1. Los 13 MikroTik no tienen credenciales API → no hay `routeros_pppoe` ni `routeros_dhcp` → la cadena MAC→PPPoE no puede correr.
2. CZWisp responde **401** a todas las consultas (verificado hoy, con y sin `x-api-key`) → no entra PII nueva.
3. El catálogo `wisp_clients` solo se escribe en el arranque en frío (`_from_catalog` se omite) y `list_clients()` devuelve vacío → **dejó de escribirse el 29-oct**.
4. Todas las lecturas usan ventanas fijas de **168 h (7 días)**. La última fila rica de este cliente se escribió el **29-oct 07:20:28** y su última copia buena en `clientes_enriquecidos` el **5-nov 07:21:05**, exactamente 168 h después. Al vencer la ventana, el serial dejó de estar en el catálogo, no hubo match, y `_build_olt_only_rows` escribió una fila vacía con `documento=""`, creando una serie nueva que tapó la buena.

Es un bucle cerrado: sin WISP no hay catálogo, sin catálogo no hay emparejamiento, sin emparejamiento solo se escriben filas OLT vacías, y esas filas son las que se leen. El sistema se está olvidando de los clientes a razón de 7 días por cliente.

Incidencias tiene el problema simétrico: **cuenta eventos crudos y muestra familias**, y **no persiste nada**. La vista se alimenta del ZSET de syslog (tope 10.000) con un escaneo de 20.000, mientras el modal de detalle pide `limit=300` (unos 4 minutos). Nadie crea `Incident` en Redis: hay **0 claves `incident*`**.

El diseño resuelve las dos cosas con una regla común: **una sola fuente de verdad por pregunta, una sola ventana por respuesta, y nada que se escriba vacío encima de algo que se sabía.**

---

## 1. Evidencia

### 1.1 El caso `HWTCcc9638ba`

| Dato | Valor | Fuente |
|---|---|---|
| Estado actual en Redis | `coincidencia="olt_only"`, nombre/documento/PPPoE/MAC vacíos, `documento="HWTCCC9638BA"` | `cli:HWTCCC9638BA` |
| Óptico | `rx=-22.59 dBm`, `tx=2.47 dBm`, `status=3`, ciclo `14:04:11Z` | `optical_power` |
| Ubicación | `OLT-SISAL-2`, `GPON0/5`, `onu_index=5_81`, nodo SISAL | `optical_power` |
| MAC aprendida | no existe para este serial | `onu_mac` |
| Historia rica | `documento=13044862`, `usuario_pppoe=sugeinec`, `nombre=SUGEINE COROMOTO COLMENARES LINAREZ`, `direccion=Sector Ojo de Agua casa s/n. Guacara-Carabobo` | `clientes_enriquecidos`, hasta 5-nov 07:21Z |
| Catálogo WISP | mismo cliente con plan, IP, precio, puerto PON | `wisp_clients`, 29-oct 07:20Z |
| Hoy | 0 puntos de `onu_mac`; 22 filas `olt_only` en 6 h; 70 en 24 h | InfluxDB |

El flujo OLT→MAC→PPPoE→DNI→WISP **nunca podría** resolver este caso hoy: no hay MAC en `onu_mac`, no hay filas PPPoE, y la consulta por documento ya no se intenta (0 consultas de 2.787 candidatos).

### 1.2 Cronología de la caída

| Fecha (15:00Z) | Series | `serial` (emparejado) | `olt_only` |
|---|---|---|---|
| 19-oct | 2.822 | 78 % | 21 % |
| 29-oct | 2.760 | 79 % | 20 % |
| 3-nov | 2.713 | 79 % | 20 % |
| **5-nov** | 2.826 | **0,2 %** | **99,8 %** |
| 7-nov | 2.908 | 0 % | 100 % |
| 17-nov | 3.288 | 0 % | 100 % |

La caída coincide al minuto con el vencimiento de las 168 h desde la última escritura del catálogo (29-oct 19:34Z global; 07:20Z para este cliente).

### 1.3 Las siete rupturas de la fuente de clientes

1. **Sin cadena MAC→PPPoE.** `routeros_pppoe`/`routeros_dhcp` no existen: `use_api` es `False`, no hay usuario/clave en `config/nodes.yaml` y `routeros_api` no está en el `venv`. En el ciclo de las 10:50: `pppoe=0 dhcp=0`.
2. **Sin cadena por documento.** `enriched_user` (histórico por serial) y `pppoe_by_mac` devuelven vacío → `dni` vacío → `doc_lookups=0` sobre 2.787 candidatos.
3. **Sin cadena por serial.** 2.387 seriales pendientes por ciclo, presupuesto 400, **0 encontrados**; el presupuesto no se reparte, y los 401 gastan cupo.
4. **CZWisp bloqueado.** 401 `{"error":"unauthorized"}` en `cliente?documento=` y `servicio?onu=`, con la clave configurada y sin ella. **1.195.850** líneas de error en logs, 60–70 k/día desde el 30-oct.
5. **Catálogo congelado.** `_persist_catalog` omite las filas `_from_catalog` y solo corre `if clients:`; con `list_clients()` vacío, `wisp_clients` no recibe una sola escritura desde el 29-oct 19:34Z.
6. **Memoria de 7 días.** `_load_wisp_catalog`, `_load_usuario_by_serial`, `_enriched_lookup` caen a 168 h/24 h; el bucket tiene **retención infinita**, así que la información existe pero es invisible para el código.
7. **Sobrescritura destructiva.** `_build_olt_only_rows` escribe campos vacíos y `documento=""`/`usuario_pppoe=""` como tags, creando una serie paralela. `_collapse_variants` ayuda solo si ambas filas están en la misma lectura; nunca resucita una fila caducada.

Además, la UI no usa una sola ruta de lectura: `find()` (`/api/clientes/vital`) arma la ficha **solo con WISP vivo + óptico**, sin memoria histórica; `find_many()` (`/vital/batch`, que es lo que consume la interfaz) usa `_enriched_lookup` con 24 h y un segundo intento de 168 h. Tres políticas distintas para la misma pregunta.

### 1.4 Por qué Incidencias miente

- **Conteo ≠ detalle.** La tarjeta cuenta eventos crudos del ZSET (`bip8` 4.667, `netwatch_up` 1.938, `netwatch_down` 1.930); la lista muestra familias agrupadas (OLT alertas: 4.759 crudos → 5 filas; MikroTik news: 2.552 → 16). Ambos números son correctos y hablan de cosas distintas sin decirlo.
- **La ventana no es la que se cree.** Se piden 6 h, pero el ZSET tiene 10.000 entradas exactas que cubren ~2 h; `_SCAN_LIMIT=20000`; el modal pide `recent?limit=300` → ~4 minutos. El detalle casi nunca pertenece al evento que se abrió.
- **No hay retención declarada.** El “histórico” es el tope del ZSET (`ZSET_MAX=10000`, `DEVICE_RECENT_MAX=1000`) más JSONL en disco. No hay política, ni fecha de corte visible, ni garantía tras reinicio.
- **No hay casos.** `IncidentStore` existe, la API `/api/v1/incidents` está montada y documentada, pero **nadie escribe**: 0 claves. No hay ID, estado, reconocimiento, cierre, evidencia ni impacto.
- **Ruido.** ~1.100 patrones `mass_down`/`cascade` por día; `fault_detection` falla con `list index out of range` (3.315 veces).

---

## 2. Intención

Que un operador pueda abrir el sistema y **creer lo que ve**: que el número de incidencias sea el número de casos reales, que el detalle corresponda a la ventana del caso, que lo que se muestra sobreviva a un reinicio, y que al buscar un serial la ficha diga todo lo que el sistema sabe —con la fecha de cada dato y sin inventar ni borrar.

## 3. Objetivos / no-objetivos / anti-objetivos

**Objetivos**

1. Incidencias con conteo y detalle derivados de la **misma** colección persistida, y ventana explícita en la UI.
2. Persistir casos con ciclo de vida (abierto → reconocido → resuelto), evidencia e impacto; sobrevivir reinicios.
3. Retención declarada, aplicada y visible por tipo de dato.
4. Una sola ruta canónica de lectura de cliente, usada por búsqueda, ficha, grupos e incidencias.
5. Ficha que **nunca** pierde un dato conocido: fusión no destructiva, procedencia y frescura por campo.
6. Cadena MAC→PPPoE→DNI→WISP ejecutándose de punta a punta, con estado por eslabón visible.
7. Recuperar la PII histórica que ya está en InfluxDB.
8. Correlación real: un incidente referencia clientes/ONUs/eventos por identificador, no por texto.

**No-objetivos**

- Reescribir el dashboard ni la estética.
- Modelos nuevos de IA o autoencoder; el LLM sigue fuera.
- Cambiar la topología, el sondeo SNMP/ICMP o los colectores de syslog.
- Histórico ilimitado en memoria caliente.

**Anti-objetivos** (aunque técnicamente funcionen, esto sería un fracaso)

- Un número de incidencias que sube porque cuenta eventos, no casos.
- Una ficha “completa” que muestra datos de otro cliente o de hace meses sin decirlo.
- Seguir escribiendo filas vacías para “no romper” la vista.
- Resolver el 401 con reintentos más agresivos.

---

## 4. Restricciones

- **CZWisp está caído para nosotros** (401). El diseño debe funcionar y decir la verdad con esa fuente en rojo; arreglar la credencial es una acción externa.
- **Los MikroTik no tienen API habilitada** para el sistema. Habilitarla requiere usuario/clave de solo lectura y decisión del dueño.
- InfluxDB conserva todo (retención infinita), pero `optical_power` es la medición más pesada (millones de puntos): toda consulta debe ir por tag y con `last()`.
- Redis 6379 es la memoria caliente; 6380 es syslog aislado. No se mezclan.
- 13 MikroTik, 11 OLT, 7 nodos; 6 equipos sin ICMP ni SNMP.
- Los servicios corren como unidades systemd; los cambios deben ser reiniciables sin perder estado.
- El idioma de trabajo y de la UI es español.

---

## 5. Decisiones

**Tomadas por el dueño**

- Esto es un proyecto con diseño escrito, no un ajuste rápido.
- Se abordan primero Incidencias y unificación de fuentes.
- La cadena MAC→PPPoE→DNI→WISP es parte de la esencia del sistema y debe cumplirse completa.

**Tomadas en este diseño (mi criterio, revisable)**

- Separar **inventario de ONU** (lo que ve la OLT) de **expediente de cliente** (lo que sabemos del abonado), unidos por serial en lectura. Así una fila OLT jamás puede borrar un expediente.
- Sustituir “ventanas de 7 días” por **último valor conocido sin caducidad + sello de frescura**. La caducidad se comunica, no se aplica borrando.
- Un **circuito de protección por fuente**: 401/5xx repetidos degradan la fuente y paran las llamadas, en vez de gastar presupuesto.
- Incidencias se persisten en Redis (casos) y se archivan en Influx/JSONL (histórico). El conteo sale del store, nunca del ZSET.

### 5.1 Decisiones del dueño (2026-11-17, tras aprobación)

- **El último dato conocido se muestra siempre**, con fecha y procedencia. Aceptado sin reservas.
- **Excepción — cambio de titular:** si un escaneo posterior detecta que el mismo equipo (serial ONU) quedó relacionado con otro PPPoE, es decir con otro cliente, se actualizan **las dos fichas**: se desvincula el ONU de la ficha anterior y se vincula a la nueva. Regla completa en §7.7.
- **CZWisp:** el dueño actualizó la clave; verificada con HTTP 200 en `cliente?documento=` y `servicio?onu=` el 17-nov. La fuente WISP pasa a ser viva.
- **MikroTik:** la API se mantiene **desactivada (`use_api: false`)**. No se habilitará sin autorización expresa; la cadena MAC→PPPoE se resuelve con WISP e histórico y el eslabón se declara `sin_api`.

### 5.2 Resoluciones de la revisión del diseño

Un lector independiente señaló siete puntos. Seis se cierran aquí con criterio de constructor o con datos del proyecto; quedan dos para el dueño (§12).

1. **Archivo de eventos (resuelto, mi criterio).** Los eventos normalizados se escriben, además del ZSET caliente, en `logs/incidents_events.jsonl` con rotación mensual y retención de 12 meses. Al resolver un caso, `evidencia[].ref` apunta a `(archivo, offset, ts)`; al archivar el caso, se **materializa una copia** del evento dentro del caso (campo `evidencia[].evento`), de modo que el detalle sigue funcionando aunque se pierda el JSONL. El texto “evento fuera de retención” solo aparece si faltan ambas copias. Formato y rotación los elige el constructor.
2. **Criterio del periodo sombra (resuelto, mi criterio).** La comparación no es “casos vs filas actuales” (universos distintos), sino: por familia y ventana de 48 h, todo evento crudo se agrupa por **clave de correlación**; se acepta cuando (a) ≥ 98 % de las claves producen exactamente 1 caso, (b) 0 casos sin evidencia, (c) 0 claves con eventos pero sin caso, y (d) el total de casos publicado coincide con `count(store)` al 100 %. Si no se cumple, se ajusta la clave; el flag se retira solo con esos cuatro números en verde.
3. **Límite de la ruta única (resuelto, mi criterio).** Pasa por `FichaService` **toda lectura que produzca una ficha o atribuya un cliente**: `/clientes/*` (búsqueda, `/vital`, `/vital/batch`, grupos), incidencias, `client_search`, notificador y agente cuando consulten identidad. Siguen leyendo Influx directamente las consultas de agregación masiva (tráfico, óptico de miles de ONUs, reportes, `fault_detector` en su fase de detección) y nunca el inventario de red crudo. Así se cumple “una respuesta por cliente” sin reescribir el dashboard ni convertir el buscador en un escáner.
4. **Compatibilidad de `/api/v1/incidents` (resuelto, mi criterio).** Se mantiene el contrato existente (`estado open|resolved`, `severidad`, `fuentes` booleanas, `/mute`, `evidencia` con valor) y se **añaden** campos nuevos (`ack` como subestado, `fuentes_detalle`, `evidencia[].ref`, `/silence` como alias de `/mute`). Nada de lo que hoy consume el endpoint rompe; los consumidores nuevos usan el contrato extendido.
5. **Cobertura histórica del acceptance de PPPoE (resuelto con datos).** En los últimos 45 días, de los 2.235 seriales con nombre, **2.235 tienen `documento`, 2.235 tienen `usuario_pppoe`, 2.235 tienen `dirección` y 2.233 tienen `teléfono`** (100 %, 100 %, 100 %, 99,9 %). La Fase 2 puede exigir los cuatro campos sin depender de las credenciales MikroTik de la Fase 3; la Fase 3 aporta *frescura*, no cobertura.

---

## 6. Diseño A — Incidencias que dicen la verdad

### 6.1 Modelo

Un **caso** (`Incident`) es una unidad de trabajo con identidad estable y ciclo de vida:

```
id            INC-YYYY-MM-DD-NNNN (estable, generado una vez)
clave         huella de correlación (equipo + puerto/servicio + tipo)
estado        open | ack | resolved
severidad     critical | warning | info
inicio        primer evento que sostiene el caso
detectado     cuando el sistema lo abrió
fin           cuando se resolvió (None si abierto)
ultimo_evento para ordenar y detectar reapertura
causa         texto + confianza
evidencia[]   {tipo, ref, valor, ts}  ← punteros, no copias de logs
impacto       {clientes, onus, pon, nodos, servicios}
afectados[]   seriales/documentos
fuentes       {olt: ok|degradada|sin_datos, mikrotik: …, wisp: …, syslog: …}
reconocida    operador + ts
silenciada_hasta
```

Un **evento normalizado** (`Event`) es la materia prima: `ts, fuente, equipo, severidad, tipo, mensaje, refs{}`. Los eventos no se muestran como incidencias: alimentan casos y, si no encajan en ninguno, quedan como “observaciones” con su propio contador.

**Regla de conteo:** el número que ve el operador es `count(casos)` por estado y severidad, leído del store. Los eventos crudos se muestran aparte y etiquetados como tales (“eventos”, no “incidencias”). Nunca se comparan dos números de universos distintos sin decirlo.

### 6.2 Ingesta → correlación → caso

```
syslog (6380) ─┐
SNMP/ICMP ─────┼→ normalizador → claves de correlación → abridor/actualizador de casos
óptico/ONU ────┤                                   │
event bus ─────┘                                   └→ store (Redis) + archivo (Influx/JSONL)
```

- **Normalizador por familia** (OLT/MikroTik/servicio) que traduce el mensaje a `tipo` canónico y extrae `equipo`, `puerto`, `serial`, `cliente`. Ya existe la mayor parte de las expresiones; se centraliza.
- **Clave de correlación** determinista: `equipo+puerto+tipo` para eventos de infraestructura; `serial` o `documento` para clientes; `olt+pon` para caídas masivas.
- **Apertura/actualización:** si existe un caso abierto con la misma clave dentro de la ventana de correlación (por defecto 30 min, configurable), se actualiza (evidencia, último evento, impacto); si no, se abre uno nuevo.
- **Cierre:** el caso se resuelve por evidencia positiva (evento de subida, ONU online, ping ok) sostenida N ciclos, no por silencio. Si no hay evidencia, queda “abierto sin señal” y se muestra como tal.
- **Reapertura:** un evento igual tras un cierre dentro de 24 h reabre el mismo caso con contador de reincidencia.
- **Anti-fatiga:** deduplicación por clave; los `mass_down`/`cascade` se agrupan en **un** caso de nodo/OLT con contador de afectados, no en 1.100 casos. Tope de casos nuevos por hora por clave (configurable) y estado “ola” para picos.

### 6.3 Detalle coherente

El modal deja de pedir “los últimos 300 logs globales”. Pide **la evidencia del caso**:

- `GET /api/v1/incidents/{id}` devuelve el caso con `evidencia[]` (punteros `ref` a eventos) y `ventana {desde, hasta}`.
- `GET /api/v1/incidents/{id}/events` resuelve los punteros contra el archivo, con `limit` por evidencia y sin recortar la ventana.
- Si un puntero ya no existe (retención), se dice: “evento fuera de retención (archivado el …)”.
- El mismo componente de UI muestra conteo, lista y detalle desde el mismo store y la misma ventana; el rótulo de ventana es obligatorio.

### 6.4 Retención real y declarada

| Dato | Dónde | Retención | Visible en UI |
|---|---|---|---|
| Casos abiertos/reconocidos | Redis | siempre | sí |
| Casos resueltos (caliente) | Redis | 30 días | sí |
| Casos resueltos (archivo) | Influx `incidents` + JSONL | 12 meses | sí, con marca de archivo |
| Eventos normalizados (caliente) | Redis (ZSET por familia) | 7 días o 50 k por familia | sí, “eventos” |
| Eventos normalizados (archivo) | `logs/incidents_events.jsonl` + copia dentro del caso | 12 meses | sí, vía detalle del caso |
| Syslog crudo | JSONL rotado | 30 días | enlace al crudo |
| Ficha de cliente (último bueno) | Redis + Influx | sin caducidad | sí, con frescura |

Reglas: todo tope es explícito en configuración, se muestra la fecha de corte en la UI y hay un job de poda que registra cuántos elementos eliminó. Nada se borra por “rotación implícita” del ZSET.

### 6.5 API y UI

- `GET /api/v1/incidents?estado=&severidad=&olt=&desde=&hasta=` → casos del store, con `total` y `ventana`.
- `GET /api/v1/incidents/{id}`, `POST /{id}/ack`, `POST /{id}/resolve`, `POST /{id}/silence` (ya existen como esqueleto; se conectan al writer).
- `GET /api/v1/incidents/stats` → conteos por estado/severidad/familia y **salud de fuentes** (última ingesta, lag, modo).
- La tarjeta “Incidencias” usa `stats`; la lista usa `incidents`; el modal usa `{id}` + `events`. Los badges de syslog se reetiquetan “eventos” y muestran su ventana.
- Si una fuente está degradada, la cabecera lo dice (“WISP sin credencial desde …”); un caso puede estar abierto con `fuentes.wisp="degradada"` y eso es información, no un error oculto.
- **Compatibilidad:** se conservan los nombres y tipos actuales del endpoint (`estado`, `severidad`, `fuentes`, `evidencia`, `/mute`). Los conceptos nuevos se añaden sin romper: `ack` como subestado separado, `fuentes_detalle`, `evidencia[].ref` y `/silence` como alias de `/mute`. Ver §5.2.4.

### 6.6 Migración de la vista actual

1. Escribir casos en paralelo a la vista actual (sombra) durante 48 h.
2. Agrupar los eventos crudos del mismo periodo por clave de correlación y verificar, por familia: ≥ 98 % de claves con 1 caso, 0 casos sin evidencia, 0 claves con eventos y sin caso, y `total publicado == count(store)`. Ajustar la clave hasta cumplir los cuatro números (§5.2.2).
3. Cambiar la UI a la nueva fuente; dejar la vista vieja detrás de un flag durante una semana.
4. Retirar el flag solo con los cuatro números en verde y el escaneo crudo fuera de la ruta de conteo.

---

## 7. Diseño B — Fuentes unificadas y ficha completa

### 7.1 Registro de fuentes

Un único **registro de fuentes** declara, para cada una: qué aporta, cómo se lee, cada cuánto, qué identificador usa, y su salud.

| Fuente | Aporta | Identificador | Estado hoy |
|---|---|---|---|
| OLT (SNMP) | OLT, PON, ONU, estado, óptico | serial | operativa |
| `onu_mac` (OLT) | MAC aprendida | serial ↔ MAC | parcial: 2 OLT, sin MAC para este serial |
| MikroTik (API) | PPPoE, MAC, IP, plan activo | usuario/MAC | **sin credenciales** |
| CZWisp (API) | cédula, nombre, dirección, plan | documento / serial | **401** |
| Histórico Influx | último valor bueno | serial/documento | **ignorado > 7 días** |
| Redis | memoria caliente | documento/serial | envenenado (todo `olt_only`) |

La ficha y las incidencias consultan **este registro**, no cada una su propia ruta.

### 7.2 Ficha canónica: fusión no destructiva

`FichaService.get(ident)` es la única ruta de lectura. Devuelve:

```
ficha: {campo: valor, ...}
procedencia: {campo: "olt" | "mikrotik" | "wisp" | "historico" | "manual"}
actualizado: {campo: ts}
frescura: {fuente: {ultimo_ok, estado}}
faltantes: [campos que se saben necesarios y no se tienen]
```

Reglas de fusión, en orden:

1. **Vivo > histórico**, pero **nunca vacío sobre lleno**. Un valor vacío no participa en la fusión; solo puede aportar el sello “revisado y sigue vacío”.
2. **Prioridad por campo** (no por fuente global): identidad civil (nombre, documento, dirección, teléfono) la manda WISP; red (usuario PPPoE, IP, MAC, plan activo) la manda MikroTik; ubicación (OLT, PON, índice, modelo) la manda la OLT; estado óptico, la OLT. Si dos fuentes discrepan, gana la de mayor prioridad y se guarda la discrepancia como evidencia.
   - **Precedencia global ante discrepancia del mismo campo:** OLT → MikroTik → CZWisp. CZWisp está desactualizada: aporta identidad civil, pero no gana a una lectura reciente de OLT o MikroTik.
   - **MAC de cliente:** la única fuente autoritativa es `routeros_pppoe.mac_address` (MikroTik). La tabla FDB de la OLT (`onu_mac.mac`, heredada por `clientes_enriquecidos.mac`) es muchos-a-muchos — una MAC aparece en cientos de seriales y un serial aprende decenas de MACs — y **no identifica clientes**. Un cruce por MAC exige coincidencia única; si hay varias coincidencias se devuelve `mac_ambigua` (sin cliente), nunca el primero. Sin datos de PPPoE se marca `sin_credencial` y el cruce por FDB se entrega como degradado.
3. **Cada campo lleva su fecha.** La UI muestra “actualizado hace X” y marca en ámbar lo que supera el umbral de su fuente (p. ej. identidad > 7 días).
4. **Sin caducidad destructiva.** El último valor bueno no se borra por antigüedad; se etiqueta.
5. **Una identidad, una ficha.** Clave canónica = documento si existe, si no serial. Los alias (serial, MAC, usuario, cédula) se indexan hacia esa clave; nunca se crean dos fichas para el mismo cliente.

El expediente se escribe en Redis con la estructura anterior y se materializa en Influx para historia. La búsqueda resuelve en este orden: alias exacto → serial → documento → nombre (con límite) → MAC (sólo si es única y autoritativa), y **siempre** devuelve la misma ficha que `/vital` y que usa Incidencias. La ruta MAC nunca elige un cliente arbitrario: resuelve primero por PPPoE de MikroTik, exige unicidad y degrada con `sin_credencial` cuando no hay API.

**Límite de la ruta única:** la usan todos los consumidores que devuelven una ficha o atribuyen un cliente (búsqueda, `/vital`, `/vital/batch`, grupos, incidencias, `client_search`, notificador, agente). Las consultas de agregación masiva (tráfico, óptico de miles de ONUs, reportes, detección de fallos) siguen leyendo Influx por su cuenta; son mediciones, no identidad de cliente (§5.2.3).

### 7.3 Reparar la cadena completa

```
OLT ──serial──> onu_mac ──MAC──> MikroTik /ppp/active ──usuario──> cédula ──> CZWisp ──> expediente
                     │                    │                          │
                     └── si no hay MAC ───┴── usar histórico serial→usuario (sin caducidad)
                                          └── si no hay API ──── marcar eslabón "sin_datos"
```

- **Eslabón 1 (MAC):** mejorar la captura `onu_mac` para todas las OLT (ya hay diseño de captura); mientras falte, usar MAC histórica del propio `onu_mac` (sin límite de 48 h).
- **Eslabón 2 (PPPoE):** habilitar `use_api` con usuario de solo lectura y `routeros_api`; escribir `routeros_pppoe`/`routeros_dhcp` con `username`, `mac_address`, IP, uptime, perfil. Si no se puede habilitar, el sistema **no finge**: la ficha muestra “PPPoE: sin fuente” y la cadena cae al histórico.
- **Eslabón 3 (cédula):** aplicar `_dni_from_pppoe` sobre el usuario (ya soporta `VN12345678-1` y `X12345678Y`), con tabla de excepciones si aparece un formato nuevo.
- **Eslabón 4 (WISP):** presupuesto separado y justo (documento y serial no compiten), caché por resultado con payload completo (no solo `found: true`), y **circuito de protección**: 5 fallos de auth consecutivos → fuente `degradada`, cero llamadas durante 15 min, una alerta única.
- **Persistencia del eslabón:** cada resolución exitosa se guarda con su payload en Redis y en `wisp_clients`/`clientes_enriquecidos`, con `_ts` real, sin omitir reescrituras por `_from_catalog`.

### 7.4 Memoria histórica y recuperación

- Cambiar la semántica de lectura: `last()` por serie **sin ventana** para identidad ya conocida (bucket infinito), con filtros de tag y series acotadas (serial/documento), y ventana corta solo para métricas pesadas (`optical_power`).
- **Job de recuperación única** (una vez, ejecutable a mano): recorrer los últimos 45 días de `clientes_enriquecidos` y `wisp_clients`, quedarse con la fila más rica por serial (nombre/documento/usuario/dirección), y sembrar Redis y el índice de alias. Resultado esperado: ~2.235 seriales con nombre de los 3.376 actuales; el resto se marca “sin PII histórica”.
- **Corrección del escritor:** `_build_olt_only_rows` deja de escribir en el expediente. El inventario de ONU va a su propia medición (`onu_state`) con tags de OLT/PON y fields de estado/óptico; el expediente solo escribe campos que conoce, y **nunca** tags vacíos que cambien la identidad de la serie.
- **Reparación de los tags:** las fichas actuales con `documento=<serial>` se migran a la clave canónica; el serial queda como alias, no como documento.

### 7.5 Degradación explícita

La ficha y la UI muestran salud por fuente:

```
OLT: ok (14:04Z) · MikroTik: sin credenciales · CZWisp: 401 desde 30-oct · Histórico: ok
```

- Si WISP falla, la ficha se sirve con lo histórico y lo dice; no se devuelve 404 ni una ficha vacía.
- Si no hay nada, se responde “no encontrado” **con la lista de fuentes consultadas**, para que el operador distinga “no existe” de “no pudimos preguntar”.
- Un campo nunca se muestra como vacío si existe un valor histórico válido; se muestra el valor con su fecha.

### 7.6 Contrato de la ficha (campos mínimos)

Identidad: `documento, tipo_documento, nombre, telefono, email, direccion`.
Servicio: `codigo_cliente, plan, precio_usd, estado_servicio, tecnologia, ip_servicio, usuario_pppoe, pppoe_status, velocidades`.
Red: `serial_onu, mac, olt, olt_ip, pon_port, puerto_pon, onu_index, onu_model, nap, zona, nodo, estado_onu, rx_power, tx_power, ultima_medicion`.
Meta: `procedencia, actualizado, frescura, faltantes, source`.

Criterio de aceptación del frente B: en una muestra aleatoria de 200 seriales con servicio activo, **≥ 95 %** muestran documento, nombre, dirección y usuario PPPoE; **0** casos de regresión rico→vacío en 30 días; **100 %** de los campos con fecha y procedencia. La cobertura histórica necesaria ya está verificada: 2.235/2.235 seriales con nombre tienen documento, usuario PPPoE y dirección; 2.233/2.235 tienen teléfono (§5.2.5), así que este criterio no depende de la Fase 3.

### 7.7 Cambio de titular del equipo (reasignación)

El "último dato conocido" se conserva siempre **salvo prueba en contrario**. La señal de cambio de titular es: el serial `S` aparece en un ciclo con un PPPoE `U2` cuyo documento derivado `D2` es distinto del documento `D1` que hoy posee `S` en su ficha.

**Confirmación:** para evitar flapping, la señal debe repetirse en dos lecturas independientes consecutivas, o venir simultáneamente de dos fuentes vivas (por ejemplo WISP `servicio?onu=` + `onu_mac`/OLT). Una MAC compartida de infraestructura o un usuario sin documento válido nunca dispara reasignación.

**Acciones, todas en el mismo ciclo y de forma idempotente:**

1. **Ficha nueva (`D2`):** se crea o actualiza con `serial_onu=S`, `usuario_pppoe=U2`, procedencia viva y `_ts` del ciclo. Si `D2` no existe en WISP, se crea un expediente pendiente identificado por `U2`/`D2` con el ONU vinculado y estado `pendiente_identificacion`; nunca se inventa nombre ni dirección.
2. **Ficha anterior (`D1`):** se conserva **toda** su PII, pero se le retira el vínculo del equipo: `serial_onu=""`, y `mac=""` solo si esa MAC pertenecía al ONU reasignado (nunca una MAC de red compartida). Se añade al historial `{serial: S, hasta: ts, motivo: "reasignado", nuevo_titular: D2}`. Es una actualización con datos reales, **no** una fila vacía.
3. **Índices:** `idx:serial:S`, `idx:mac:<mac>` e `idx:user:<U2>` dejan de apuntar a `D1` y apuntan a `D2`. Un serial solo puede tener un titular vigente.
4. **Persistencia:** se escriben las dos fichas canónicas en Influx y Redis; la serie antigua se cierra con su último valor bueno (ya sin serial) y la nueva queda como serie vigente. No se genera una fila `olt_only` para `S`.
5. **Auditoría y correlación:** se emite un evento `cambio_titular` al bus con `{serial, de: D1, a: D2, usuario_anterior, usuario_nuevo, ts, fuentes}` y se abre una incidencia tipo `cambio_titular` (severidad `info`, evidencia: ambos PPPoE y el histórico de vínculos). La operación se registra en `audit.jsonl`.

**Casos límite:** si `D1 == D2` no hay cambio; si `U2` es un usuario auxiliar/prueba (lista corta configurable) se ignora; si el cambio se revierte en el siguiente ciclo, se conserva el historial de ambos vínculos y queda vigente la última confirmación. El criterio de aceptación es: tras una reasignación, **una sola** ficha contiene el serial, **ninguna** ficha conserva un PPPoE ajeno y el evento de auditoría existe.

---

## 8. Plan por fases

Cada fase es desplegable y verificable por separado; ninguna deja el sistema peor que antes.

**Fase 0 — Freno y verdad (1–2 días)**
- Circuito de protección CZWisp (parar los 60 k/día), alerta única de credencial.
- Prohibir escrituras de campos vacíos y tags vacíos en el expediente.
- Mostrar en la ficha/UI la salud de fuentes y la ventana de cada número.
- *Aceptación:* los 401 cesan; ninguna ficha puede empeorar por un ciclo.

**Fase 1 — Recuperación de memoria (2–3 días)**
- Lectura de último valor bueno sin ventana para identidad.
- Job de recuperación de 45 días → Redis.
- Clave canónica y alias; migración de `documento=<serial>`.
- *Aceptación:* ≥ 2.000 fichas con nombre recuperadas; búsqueda por serial devuelve la ficha rica de `HWTCcc9638ba` con fecha 5-nov.

**Fase 2 — Ruta única de ficha (3–4 días)**
- `FichaService` canónico; `/vital`, `/vital/batch`, búsqueda, grupos e incidencias lo usan.
- Fusión por campo con procedencia/frescura; narrativa de “sin fuente” en vez de vacío.
- *Aceptación:* una sola respuesta para el mismo serial en los tres endpoints; muestra de 200 ≥ 95 %.

**Fase 3 — Cadena completa (3–5 días, depende del dueño)**
- Credenciales MikroTik de solo lectura, `pppoe`/`dhcp` en Influx; cadena MAC→PPPoE→DNI→WISP.
- Presupuesto justo y caché con payload completo.
- *Aceptación:* para seriales con MAC aprendida, la ficha se resuelve sin histórico; tasa de match reportada por eslabón.

**Fase 4 — Incidencias persistentes (4–6 días)**
- Store de casos, normalizador, correlación, ciclo de vida, API conectada.
- Retención y poda con métricas; UI desde el store.
- *Aceptación:* conteo = casos persistidos; detalle = ventana del caso; reinicio sin pérdida; reducción medible de casos por ruido.

**Fase 5 — Retirada del camino viejo (1–2 días)**
- Eliminar conteo por escaneo crudo, `_from_catalog` skip, ventanas 168 h en identidad y la doble escritura de fichas.

---

## 9. Verificación

- **Pruebas de contrato** por fuente: cada una devuelve lo declarado o `sin_datos`, nunca lanza.
- **Prueba de regresión de ficha:** fixture con fila rica + ciclo vacío posterior → la ficha sigue rica y la fecha no cambia.
- **Prueba de conteo:** N eventos de una familia con la misma clave → 1 caso con N evidencias; el total coincide con el store.
- **Prueba de ventana:** el detalle de un caso de hace 3 h incluye sus eventos aunque haya 10 k posteriores.
- **Prueba de reinicio:** matar API y scheduler, reiniciar, los casos y fichas siguen.
- **Observabilidad:** métricas `fichas_con_pii`, `fichas_por_fuente`, `match_por_eslabon`, `casos_abiertos`, `eventos_por_caso`, `fuente_estado`, `podados_por_tipo`. Panel de salud de fuentes.
- **Prueba de verdad del caso:** `HWTCcc9638ba` debe mostrar nombre, cédula, dirección, PPPoE, plan, OLT/PON y óptico del último ciclo, con fecha de cada bloque.

---

## 10. Riesgos

| Riesgo | Mitigación |
|---|---|
| CZWisp no entrega credencial válida | Todo el frente B funciona con histórico + OLT; la carencia se muestra, no se oculta |
| MikroTik sin API | Cadena cae a histórico; se reporta el eslabón faltante; no se inventa PPPoE |
| Influx se satura con lecturas sin ventana | Solo consultas por tag/serie acotada; `optical_power` con `last()` y ventana corta; caché en Redis |
| Recuperación masiva lenta | Job por lotes, en segundo plano, idempotente, con progreso |
| Cambio de conteo percibido como “bajaron las incidencias” | Periodo sombra de 48 h y rótulos explícitos “casos” vs “eventos” |
| Correlación demasiado agresiva | Claves deterministas, ventana configurable, evidencia visible y reapertura auditada |

---

## 11. Lo que queda al constructor

- Estructura exacta de claves Redis y nombres de mediciones, siguiendo `src/models.py` y el estilo de `src/incidents/store.py`.
- Diseño fino del normalizador por familia (reutilizar las expresiones existentes de syslog/OLT/MikroTik).
- Umbrales concretos de correlación, silencio y frescura por fuente (con valores por defecto conservadores).
- Estrategia de poda y formato del archivo de casos.
- Mecánica del job de recuperación (lotes, reanudación, reporte).
- Orden interno de las fases 0–2 si conviene paralelizar.

---

## 12. Decisiones del dueño — resueltas

| Decisión | Respuesta | Consecuencia |
|---|---|---|
| ¿Mostrar el último dato conocido con fecha? | **Sí, absolutamente**, salvo cambio de titular detectado | Se implementa §7.2 + §7.7; el criterio del 95 % se mantiene |
| Cambio de titular | Si el mismo serial pasa a otro PPPoE, **se actualizan las dos fichas** (la anterior se desvincula, la nueva se vincula) | Nueva sección §7.7, con auditoría e incidencia `cambio_titular` |
| Clave CZWisp | **Actualizada por el dueño**; verificada HTTP 200 el 17-nov | Fase 3 puede usar WISP como fuente viva |
| API MikroTik | **Desactivada (`false`) por ahora** | No se habilita; los eslabones PPPoE se sirven de WISP + histórico y se marcan `sin_api` |
| Retención de incidencias | Sin objeción; se adopta el default del diseño | 30 días caliente + 12 meses archivo |
| Volumen de alertas | Sin objeción; default configurable | Se fija al implementar con valor conservador |

El caso `HWTCcc9638ba` queda fijado como prueba de aceptación del frente B (§9).
