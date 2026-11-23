# Incidencias veraces y ficha unificada — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Hacer que Incidencias cuente y muestre casos persistidos reales, y que la ficha de cliente se complete siempre con fusión no destructiva, fuentes declaradas y reasignación de titular.

**Architecture:** Se añade un núcleo puro de fusión (`ficha_merge`) y un lector canónico (`FichaService`) usado por búsqueda, ficha e incidencias; el enriquecedor deja de sobrescribir el expediente con filas vacías y separa inventario de ONU; el pipeline de incidencias normaliza, correlaciona y persiste casos en Redis con archivo de evidencia.

**Tech Stack:** Python 3.13, FastAPI, Redis 6379/6380, InfluxDB 2 (Flux), pytest, systemd.

**Spec:** `docs/superpowers/specs/2026-11-17-monitoreo-incidencias-y-fuentes-design.md`

## Global Constraints

- API MikroTik en **modo solo lectura**: `routeros_api` instalado; cuando no hay credenciales o `use_api: false` se degrada con `sin_credencial`, nunca se finge MAC autoritativa. La MAC canónica de cliente es `routeros_pppoe.mac_address`; la FDB de la OLT (`onu_mac.mac`) es ruido muchos-a-muchos y no identifica clientes.
- CZWisp tiene clave válida (HTTP 200 verificada el 17-nov); toda fuente puede degradarse y debe declararse, nunca fingirse.
- El último dato conocido se muestra siempre con fecha y procedencia; la única excepción es reasignación confirmada (spec §7.7).
- Ningún ciclo puede escribir campos/tags vacíos encima de un expediente con datos (spec §7.2).
- Las identidades no usan ventanas de 168 h; solo las métricas pesadas (`optical_power`) conservan `last()` con ventana corta.
- Contrato `/api/v1/incidents` existente se conserva; lo nuevo se añade (spec §5.2.4).
- Idioma de UI y mensajes: español. Un commit por tarea, sin secretos en el diff.
- Checkpoint: `718a369` / tag y rama `checkpoint-2026-11-17-pre-implementacion`.

## Review Focus

- **Fila rica antigua + ciclo vacío posterior:** la ficha conserva nombre/documento y su fecha; no se degrada. Test en Tarea 5.
- **Mismo serial con otro PPPoE:** se desvincula de `D1` y se vincula a `D2`, con auditoría; un solo titular vigente. Test en Tareas 1 y 9.
- **CZWisp devuelve 401:** se detiene el disparo de peticiones, la fuente se marca `degradada` y la ficha se sirve del histórico. Test en Tarea 2.
- **Detalle de incidencia tras poda del ZSET:** `evidencia[].evento` copiado permite resolver el detalle. Test en Tarea 7.
- **Conteo vs detalle:** `stats.total == count(store)` y el modal usa la ventana del caso. Test en Tarea 8.

---

### Task 1: Núcleo puro de fusión y reasignación

**Files:**
- Create: `src/ficha_merge.py`
- Test: `tests/test_ficha_merge.py`

**Interfaces:**
- Produces: `merge_ficha(base: dict, fuentes: list[dict], ahora: float) -> dict`; `detect_reassignment(serial: str, usuario_actual: str, documento_actual: str, usuario_observado: str, documento_observado: str) -> bool`; `apply_reassignment(fichas: dict[str, dict], serial: str, usuario_anterior: str, usuario_nuevo: str, doc_anterior: str, doc_nuevo: str, ts: float) -> dict[str, dict]`. `Campo` con `valor, fuente, ts`. Convención: claves `_procedencia`, `_actualizado`, `_historial_vinculos`.

- [ ] **Step 1: Write the failing tests**

`tests/test_ficha_merge.py`:
```python
def test_merge_nunca_vacia_sobre_lleno():
    base = {"nombre": "SUGEINE COROMOTO COLMENARES LINAREZ", "_procedencia": {"nombre": "wisp"}, "_actualizado": {"nombre": 100.0}}
    out = merge_ficha(base, [{"nombre": "", "documento": "13044862"}], ahora=200.0)
    assert out["nombre"] == "SUGEINE COROMOTO COLMENARES LINAREZ"
    assert out["_actualizado"]["nombre"] == 100.0
    assert out["documento"] == "13044862"

def test_detecta_cambio_de_titular():
    assert detect_reassignment("HWTCCC9638BA", "sugeinec", "13044862", "otrouser", "99999999") is True
    assert detect_reassignment("HWTCCC9638BA", "sugeinec", "13044862", "sugeinec", "13044862") is False

def test_reasignacion_actualiza_ambas_fichas():
    fichas = {"13044862": {"documento": "13044862", "serial_onu": "HWTCCC9638BA", "usuario_pppoe": "sugeinec", "nombre": "SUGEINE"},
              "99999999": {"documento": "99999999", "nombre": "NUEVO"}}
    out = apply_reassignment(fichas, "HWTCCC9638BA", "sugeinec", "otrouser", "13044862", "99999999", 1000.0)
    assert out["13044862"]["serial_onu"] == ""
    assert out["13044862"]["nombre"] == "SUGEINE"
    assert out["99999999"]["serial_onu"] == "HWTCCC9638BA"
    assert out["13044862"]["_historial_vinculos"][-1]["nuevo_titular"] == "99999999"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./venv/bin/python -m pytest tests/test_ficha_merge.py -v`
Expected: FAIL con `ModuleNotFoundError: No module named 'src.ficha_merge'`.

- [ ] **Step 3: Implement `src/ficha_merge.py`**

`Campo` dataclass y `merge_ficha`: ignorar valores `None`/`""`; `fuentes` se aplican en orden (la última con valor no vacío gana); copiar `_procedencia`/`_actualizado` por campo; conservar `_historial_vinculos`. `detect_reassignment`: exige serial común, documento y usuario distintos, y documentos no vacíos. `apply_reassignment`: devuelve copia de `fichas`, desvincula `doc_anterior` (serial y mac del ONU), vincula `doc_nuevo`, añade entrada de historial a ambas, sin mutar las originales.

- [ ] **Step 4: Run test to verify it passes**

Run: `./venv/bin/python -m pytest tests/test_ficha_merge.py -v`
Expected: 3 PASS.

- [ ] **Step 5: Commit**

```bash
git add src/ficha_merge.py tests/test_ficha_merge.py
git commit -m "feat: nucleo de fusion no destructiva y reasignacion de titular"
```

---

### Task 2: Salud de fuentes y cortocircuito de CZWisp

**Files:**
- Create: `src/source_health.py`
- Modify: `src/wisp_client.py:253-283` (`_get`, `_get_ex`), `src/wisp_client.py:400-436` (`fetch_by_serial_ex`)
- Test: `tests/test_source_health.py`

**Interfaces:**
- Produces: `SourceHealth(nombre: str)` con `record_ok()`, `record_error(tipo: str)`, `degradada: bool`, `degrado_desde: Optional[float]`, `debe_consultar(ahora: float) -> bool`, `a_dict() -> dict`; `AUTH_ERRORES_PARA_DEGRADAR = 5`, `REINTENTO_SEGUNDOS = 900`. `WispClient.health: SourceHealth`.

- [ ] **Step 1: Write the failing tests**

`tests/test_source_health.py`:
```python
def test_degrada_tras_cinco_401_y_deja_de_consultar():
    h = SourceHealth("czwisp")
    for _ in range(5): h.record_error("401")
    assert h.degradada is True
    assert h.debe_consultar(1000.0) is False
    assert h.debe_consultar(1000.0 + 901) is True
    h.record_ok()
    assert h.degradada is False

def test_error_de_red_no_cuenta_como_auth():
    h = SourceHealth("czwisp")
    for _ in range(10): h.record_error("timeout")
    assert h.degradada is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./venv/bin/python -m pytest tests/test_source_health.py -v`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement `src/source_health.py` y conectar `WispClient`**

`record_error("401")` incrementa contador; al llegar a 5 marca `degradada` con timestamp. `debe_consultar` devuelve `False` mientras no pasen 900 s. Los errores de red/5xx no degradan por auth pero sí incrementan un contador general. En `WispClient.__init__` crear `self.health = SourceHealth("czwisp")`; `_get_ex` llama `record_ok()` en 200/404 y `record_error("401")` cuando `status_code == 401`; `fetch_by_serial_ex` y `fetch_by_document_ex` devuelven `(None, False)` sin llamar a la red si `not self.health.debe_consultar(time.time())`.

- [ ] **Step 4: Run test to verify it passes**

Run: `./venv/bin/python -m pytest tests/test_source_health.py tests/test_client_enricher.py -q`
Expected: todos PASS (los tests existentes usan sesiones falsas y no degradan).

- [ ] **Step 5: Commit**

```bash
git add src/source_health.py src/wisp_client.py tests/test_source_health.py
git commit -m "fix: cortocircuitar consultas a CZWisp tras fallos de autenticacion"
```

---

### Task 3: Lector canónico `FichaService`

**Files:**
- Create: `src/ficha_service.py`
- Test: `tests/test_ficha_service.py`

**Interfaces:**
- Consumes: `merge_ficha` (Tarea 1), `SourceHealth` (Tarea 2), `ClientStore.get_ficha/by_serial/by_user` (`src/redis_store.py`).
- Produces: `FichaService(influx, wisp, store=None)`; `get(serial=None, documento=None, mac=None, nombre=None) -> dict` con forma `{"found": bool, "ficha": dict, "fuentes": dict}`; `historico_por_serial(serial: str) -> dict` (consulta Influx sin ventana, por tag).

- [ ] **Step 1: Write the failing test**

`tests/test_ficha_service.py`:
```python
class FakeInflux:
    def query(self, flux):
        assert "1970-01-01T00:00:00Z" in flux   # sin ventana de 168 h
        return [{"_field": "nombre", "_value": "SUGEINE COROMOTO COLMENARES LINAREZ",
                 "serial_onu": "HWTCCC9638BA", "documento": "13044862",
                 "usuario_pppoe": "sugeinec", "_time": "2026-11-05T07:21:05Z"}]

def test_historico_gana_cuando_wisp_falla():
    class WispFalla:
        health = SourceHealth("czwisp")
        def fetch_by_serial(self, s): return None
    svc = FichaService(FakeInflux(), WispFalla())
    r = svc.get(serial="HWTCcc9638ba")
    assert r["found"] is True
    assert r["ficha"]["nombre"] == "SUGEINE COROMOTO COLMENARES LINAREZ"
    assert r["ficha"]["_procedencia"]["nombre"] == "historico"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./venv/bin/python -m pytest tests/test_ficha_service.py -v`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement `src/ficha_service.py`**

`get` resuelve en orden: OLT (serial/PON/estado) → MikroTik (PPPoE/MAC) → CZWisp (identidad civil), con histórico Influx y Redis como respaldo no destructivo; fusiona con `merge_ficha` dando prioridad a la fuente de mayor precedencia para cada campo (§7.2 de la spec). `historico_por_serial` consulta `clientes_enriquecidos` con `range(start: 1970-01-01T00:00:00Z)`, filtro de tag `serial_onu == <serial>` y `last()` por campo; devuelve dict de campo→valor con `_time`. Si no hay nada, `found=False` y `fuentes` indica cuáles se consultaron. Reutiliza `normalize_client` si el objeto WISP viene crudo.

**Regla de MAC (fix de ambigüedad):** la resolución por MAC no toma el primer resultado. Busca primero en `routeros_pppoe.mac_address` y, sólo en su ausencia, cruza la FDB; exige coincidencia única (`mac_ambigua` si hay varias) y marca `sin_credencial` cuando no hay datos de PPPoE. Tests de regresión: `94:FF:61:4B:4E:45` y `54:84:dc:2c:8f:8c` no pueden devolver un cliente arbitrario; seriales `CMDCb00aca31` (KARELIS) y `ADCGC46B2CBB` (ELVIS), documento y nombre siguen resolviendo.

- [ ] **Step 4: Run test to verify it passes**

Run: `./venv/bin/python -m pytest tests/test_ficha_service.py -q`
Expected: 1 PASS.

- [ ] **Step 5: Commit**

```bash
git add src/ficha_service.py tests/test_ficha_service.py
git commit -m "feat: lector canónico de ficha con historico sin caducidad"
```

---

### Task 4: Conectar los endpoints de cliente al lector canónico

**Files:**
- Modify: `src/api/routes/clientes.py:172-200` (`_get_client_search`), `:249-290` (`buscar`), `:372-395` (`vital`)
- Test: `tests/test_clientes_api.py`, `tests/test_client_search_batch.py`

**Interfaces:**
- Consumes: `FichaService.get` (Tarea 3). Produce: `_get_ficha_service()` en rutas; mismos esquemas de respuesta y enmascaramiento por rol.

- [ ] **Step 1: Write the failing test**

En `tests/test_clientes_api.py` añadir:
```python
def test_vital_devuelve_ficha_historica_cuando_wisp_cae(client, monkeypatch):
    monkeypatch.setattr("src.api.routes.clientes._get_ficha_service", lambda: FakeServiceConFichaRich())
    r = client.post("/api/clientes/vital", json={"serial": "HWTCcc9638ba"})
    assert r.status_code == 200
    assert r.json()["ficha"]["nombre"] == "SUGEINE COROMOTO COLMENARES LINAREZ"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./venv/bin/python -m pytest tests/test_clientes_api.py::test_vital_devuelve_ficha_historica_cuando_wisp_cae -q`
Expected: FAIL (el endpoint no usa `FichaService`).

- [ ] **Step 3: Implement el cambio de ruta**

Añadir `_get_ficha_service()` con el mismo patrón de lock global que `_get_client_search`. En `/vital`, usar `FichaService.get` en lugar de `ClientSearchService.find`, manteniendo `_apply_masking` y el 404 solo cuando `found` sea `False`. En `/vital/batch`, fusionar cada resultado con `FichaService.get` cuando `find_many` no traiga ficha. No cambiar `/api/clientes/vital/batch` ni las firmas de petición.

- [ ] **Step 4: Run test to verify it passes**

Run: `./venv/bin/python -m pytest tests/test_clientes_api.py tests/test_client_search_batch.py -q`
Expected: todos PASS.

- [ ] **Step 5: Commit**

```bash
git add src/api/routes/clientes.py tests/test_clientes_api.py
git commit -m "feat: servir fichas desde el lector canonico en la API de clientes"
```

---

### Task 5: Escritor no destructivo y separación de inventario

**Files:**
- Modify: `src/client_enricher.py:186-204` (`_build_olt_only_rows`), `:527-560` (`_load_rows`), `:804-840` (`_load_wisp_catalog`), `:890-960` (`_persist_catalog`, `_persist_matched`)
- Test: `tests/test_client_enricher.py`

**Interfaces:**
- Consumes: `merge_ficha` (Tarea 1). Produce: `_persist_matched` escribe dos mediciones: `clientes_enriquecidos` (solo campos con valor) y `onu_state` (serial, olt, pon, estado, rx/tx); `_build_olt_only_rows` ya no produce filas para `clientes_enriquecidos`.

- [ ] **Step 1: Write the failing test**

En `tests/test_client_enricher.py`:
```python
def test_ciclo_vacio_no_escribe_campos_vacios_en_el_expediente():
    enr = ClientEnricher(fake_influx, fake_wisp, config)
    enr._persist_matched([{"serial_onu": "HWTCCC9638BA", "nombre": "", "documento": ""}])
    escritos = [p for p in fake_influx.points if p.measurement == "clientes_enriquecidos"]
    assert escritos == []
    inventario = [p for p in fake_influx.points if p.measurement == "onu_state"]
    assert inventario and inventario[0].tags["serial_onu"] == "HWTCCC9638BA"

def test_catalogo_se_resiembrа_cada_ciclo():
    enr._persist_catalog([{"_from_catalog": True, "documento": "13044862", "nombre": "SUGEINE"}])
    assert any(p.measurement == "wisp_clients" for p in fake_influx.points)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./venv/bin/python -m pytest tests/test_client_enricher.py -q`
Expected: 2 FAIL.

- [ ] **Step 3: Implement el cambio**

En `_persist_matched`, si `m` no tiene `documento` ni `nombre`, no escribir `clientes_enriquecidos`; escribir siempre `onu_state`. En `_persist_catalog`, eliminar el `continue` de `_from_catalog` (mantener `_ts` original en fields). En `_load_rows`, reemplazar `-168h` por `1970-01-01T00:00:00Z` para `onu_location` y pppoe/dhcp; en `_load_wisp_catalog` y `_load_usuario_by_serial`, lo mismo. En `run()`, llamar `_persist_catalog` sin la condición `if clients:`.

- [ ] **Step 4: Run test to verify it passes**

Run: `./venv/bin/python -m pytest tests/test_client_enricher.py -q`
Expected: todos PASS.

- [ ] **Step 5: Commit**

```bash
git add src/client_enricher.py tests/test_client_enricher.py
git commit -m "fix: evitar que un ciclo OLT-only borre el expediente del cliente"
```

---

### Task 6: Recuperación histórica y reconstrucción sin ventana

**Files:**
- Create: `scripts/recover_client_history.py`
- Modify: `src/redis_store.py:152-168` (`rebuild_from_influx`)
- Test: `tests/test_redis_store.py`

**Interfaces:**
- Produces: `recover(serial: str) -> Optional[dict]`; `main()` por lotes con `--dry-run` y `--limit`; `ClientStore.rebuild_from_influx(influx, hours: Optional[int] = None)` — `None` consulta desde `1970-01-01T00:00:00Z`.

- [ ] **Step 1: Write the failing test**

En `tests/test_redis_store.py`:
```python
def test_rebuild_sin_ventana_incluye_fila_antigua():
    store.rebuild_from_influx(fake_influx_con_fila_del_5_nov, hours=None)
    assert "1970-01-01T00:00:00Z" in fake_influx.ultima_query
    ficha = store.get_ficha("13044862")
    assert ficha["nombre"] == "SUGEINE COROMOTO COLMENARES LINAREZ"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./venv/bin/python -m pytest tests/test_redis_store.py -q`
Expected: FAIL.

- [ ] **Step 3: Implement**

`rebuild_from_influx` construye `range` con `1970-01-01T00:00:00Z` cuando `hours is None`. `recover` consulta `clientes_enriquecidos` y `wisp_clients` por serial desde 45 días, elige la fila más rica por `nombre/documento/usuario`, la escribe en Redis vía `ClientStore.rebuild` sobre las fichas existentes. Idempotente: no sobrescribe un campo ya lleno con vacío.

- [ ] **Step 4: Run test to verify it passes**

Run: `./venv/bin/python -m pytest tests/test_redis_store.py -q`
Expected: todos PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/recover_client_history.py src/redis_store.py tests/test_redis_store.py
git commit -m "feat: recuperar fichas historicas sin limite de siete dias"
```

---

### Task 7: Modelo y pipeline de incidencias persistentes

**Files:**
- Modify: `src/incidents/store.py:60-105` (campos nuevos compatibles), `:239-320` (índice por clave)
- Create: `src/incidents/pipeline.py`
- Test: `tests/test_incidents_pipeline.py`

**Interfaces:**
- Consumes: `Incident`, `IncidentStore` existentes. Produce: `Event(tipo, fuente, equipo, ts, refs)`; `normalize_event(raw: dict) -> Event`; `correlation_key(event: Event) -> str`; `IncidentPipeline(store, ventana_segundos=1800, max_por_hora=20)` con `procesar(eventos: list[Event]) -> dict` y `registrar_cambio_titular(datos: dict) -> Incident`. Campos nuevos en `Incident`: `clave`, `ultimo_evento`, `fuentes_detalle: dict`, `historial_estados: list` (serializados como JSON, con defaults).

- [ ] **Step 1: Write the failing tests**

`tests/test_incidents_pipeline.py`:
```python
def test_veinte_eventos_misma_clave_son_un_caso():
    store = IncidentStore(FakeRedis())
    p = IncidentPipeline(store)
    evs = [normalize_event({"tipo": "bip8", "fuente": "olt", "equipo": "OLT-SISAL-2", "puerto": "GPON0/5", "ts": 1000+i}) for i in range(20)]
    out = p.procesar(evs)
    assert out["casos_creados"] == 1
    caso = store.list_all(10)[0]
    assert len(caso.evidencia) == 20

def test_evidencia_lleva_copia_del_evento():
    caso = p.procesar([normalize_event({...})]) and store.list_all(1)[0]
    assert caso.evidencia[0]["evento"]["tipo"] == "bip8"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./venv/bin/python -m pytest tests/test_incidents_pipeline.py -v`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement**

`correlation_key` = `equipo|puerto|tipo` normalizado. `procesar`: agrupa por clave, busca caso abierto en Redis por `inc:key:<hash>`; si existe y `ts - ultimo_evento <= ventana`, actualiza evidencia/impacto/último evento; si no, crea uno con `id` generado por `Incident`, guarda y actualiza índice por clave. `registrar_cambio_titular` crea un caso `causa="cambio_titular"`, severidad `info`, con evidencia de ambos PPPoE. Cada `evidencia` incluye `ref` y copia `evento`. Nada de esto toma datos del ZSET directamente.

- [ ] **Step 4: Run test to verify it passes**

Run: `./venv/bin/python -m pytest tests/test_incidents_pipeline.py -q`
Expected: 2 PASS.

- [ ] **Step 5: Commit**

```bash
git add src/incidents/store.py src/incidents/pipeline.py tests/test_incidents_pipeline.py
git commit -m "feat: persistir casos de incidencia con evidencia y correlacion"
```

---

### Task 8: Ingesta a pipeline, archivo de eventos y API de estadísticas

**Files:**
- Modify: `scripts/log_monitor.py` (punto de ingesta), `src/api/routes/incidents.py:1-60` (store compartido), `:48-90` (listado), `:203-235` (`/mute`)
- Create: `src/api/routes/incidents.py` → `GET /stats` y `GET /{id}/events`
- Test: `tests/test_incidents_routes.py`

**Interfaces:**
- Consumes: `IncidentPipeline` (Tarea 7). Produce: `get_pipeline()` en rutas; `GET /api/v1/incidents/stats` con `{total, por_estado, por_severidad, ventana, fuentes}`; `GET /{id}/events` resolviendo `evidencia[].evento`.

- [ ] **Step 1: Write the failing test**

En `tests/test_incidents_routes.py`:
```python
def test_stats_cuenta_casos_no_eventos(client, fake_redis_con_3_casos):
    r = client.get("/api/v1/incidents/stats")
    assert r.status_code == 200
    assert r.json()["total"] == 3
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./venv/bin/python -m pytest tests/test_incidents_routes.py::test_stats_cuenta_casos_no_eventos -q`
Expected: FAIL (404).

- [ ] **Step 3: Implement**

`get_pipeline()` usa el mismo Redis que `get_incident_store()`. `log_monitor` llama `pipeline.procesar([normalize_event(l) ...])` tras cada lote y escribe `logs/incidents_events.jsonl` con `json.dumps` por línea. `/stats` lee `store.list_all(10000)` y agrupa; `/events` devuelve la copia `evento` de cada evidencia, y si falta, `{"archivado": True, "ts": ...}`. Mantener `/mute` y añadir `/silence` como alias.

- [ ] **Step 4: Run test to verify it passes**

Run: `./venv/bin/python -m pytest tests/test_incidents_routes.py tests/test_syslog_relay.py -q`
Expected: todos PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/log_monitor.py src/api/routes/incidents.py tests/test_incidents_routes.py
git commit -m "feat: alimentar incidencias desde syslog y publicar conteo real"
```

---

### Task 9: Reasignación integrada en el ciclo de enriquecimiento

**Files:**
- Modify: `src/client_enricher.py:438-524` (`run`), `src/ficha_service.py` (método `usuarios_por_serial`)
- Test: `tests/test_reassignment.py`

**Interfaces:**
- Consumes: `detect_reassignment`, `apply_reassignment` (Tarea 1), `IncidentPipeline.registrar_cambio_titular` (Tarea 7), `FichaService.usuarios_por_serial()` (nuevo: mapping serial→usuario desde Influx sin ventana).

- [ ] **Step 1: Write the failing test**

`tests/test_reassignment.py`:
```python
def test_cambio_de_pppoe_desvincula_vieja_y_vincula_nueva(fake_influx, fake_wisp):
    enr = ClientEnricher(fake_influx, fake_wisp, config, ficha=FichaService(...), pipeline=FakePipeline())
    enr.run()
    fichas = {f["documento"]: f for f in fake_redis.fichas()}
    assert fichas["13044862"]["serial_onu"] == ""
    assert fichas["99999999"]["serial_onu"] == "HWTCCC9638BA"
    assert fake_pipeline.casos[0].causa == "cambio_titular"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./venv/bin/python -m pytest tests/test_reassignment.py -v`
Expected: FAIL (`ClientEnricher` no acepta `ficha`/`pipeline`).

- [ ] **Step 3: Implement**

Ampliar `ClientEnricher.__init__` con `ficha=None, pipeline=None` (opcionales). Al final de `run()`, comparar mapping `serial→usuario` del ciclo contra `ficha.usuarios_por_serial()`; si `detect_reassignment`, exigir confirmación en dos ciclos consecutivos	vía estado en `data/enrichment_state.json` (`reasignaciones_pendientes`), aplicar `apply_reassignment`, persistir ambas fichas con `_persist_matched`, indexar alias en Redis y llamar `pipeline.registrar_cambio_titular`. Escribir `audit.jsonl` con antes/después.

- [ ] **Step 4: Run test to verify it passes**

Run: `./venv/bin/python -m pytest tests/test_reassignment.py tests/test_client_enricher.py -q`
Expected: todos PASS.

- [ ] **Step 5: Commit**

```bash
git add src/client_enricher.py src/ficha_service.py tests/test_reassignment.py
git commit -m "feat: reasignar titular del ONU en dos fichas con auditoria"
```

---

### Task 10: Retención, recarga de credencial y verificación en vivo

**Files:**
- Create: `scripts/incidents_retention.py`
- Modify: `src/scheduler_cli.py:1-20` (cargar `.env.ia` como hace `src/api/main.py`), `src/api/static/index.html` (etiquetas “eventos”/“casos” y ventana del modal)
- Test: `tests/test_incidents_retention.py`

**Interfaces:**
- Produces: `poda(store, dias_calientes=30, dias_archivo=365) -> dict` con conteos; `_load_env()` en `scheduler_cli` usando `dotenv.load_dotenv(override=False)` sobre `.env.ia` y `.env`.

- [ ] **Step 1: Write the failing test**

`tests/test_incidents_retention.py`:
```python
def test_poda_archivia_resueltos_viejos_y_deja_abiertos():
    store = IncidentStore(FakeRedis())
    store.save(Incident(id="vieja", estado="resolved", inicio=1, ...))
    store.save(Incident(id="abierta", estado="open", inicio=1, ...))
    out = poda(store, ahora=1000000)
    assert out["archivados"] == 1
    assert any(i.id == "abierta" for i in store.list_all(10))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./venv/bin/python -m pytest tests/test_incidents_retention.py -q`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement**

`poda` archivia casos resueltos con `inicio` anterior al corte en `logs/incidents_archive.jsonl` y los elimina del ZSET; nunca toca abiertos/reconocidos; devuelve conteos para métricas. En `scheduler_cli` cargar el entorno antes de `WispClient(...)` para tomar la clave actualizada. En la UI, cambiar los badges que cuentan syslog a “eventos” con su ventana, y el modal de incidencia para mostrar `ventana {desde,hasta}` y los eventos del caso.

- [ ] **Step 4: Run test to verify it passes**

Run: `./venv/bin/python -m pytest tests/test_incidents_retention.py -q && ./venv/bin/python -m pytest -q`
Expected: todos PASS, sin regresiones.

- [ ] **Step 5: Verificación en vivo y commit**

```bash
./venv/bin/python scripts/recover_client_history.py --limit 50
./venv/bin/python - <<'EOF'
import sys, requests; sys.path.insert(0,'.')
from src.ficha_service import FichaService
# construir con la config real e imprimir ficha de HWTCcc9638ba
EOF
git add scripts/incidents_retention.py src/scheduler_cli.py src/api/static/index.html tests/test_incidents_retention.py
git commit -m "feat: retencion explicita de incidencias y recarga de credencial WISP"
```

---

## Self-Review

- **Cobertura del spec:** §6.1–6.5 → Tareas 7, 8, 10; §6.6 → Tarea 8; §7.1–7.2 → Tareas 1, 3; §7.3 → Tareas 2, 5 (MikroTik queda declarado `sin_api` por decisión del dueño); §7.4 → Tareas 5, 6; §7.5 → Tareas 2, 3; §7.6 → Tareas 3, 4; §7.7 → Tareas 1, 9; §8 fases → orden de tareas; §9 verificación → Tarea 10.
- **Tipos:** `FichaService.get` devuelve `{"found","ficha","fuentes"}` en Tarea 3 y se consume igual en Tarea 4; `apply_reassignment` devuelve `dict[str, dict]` en Tarea 1 y se consume en Tarea 9; `IncidentPipeline.procesar` devuelve `dict` y se consume en Tarea 8.
- **Proporción:** el plan decide archivos, firmas, umbrales y pruebas; no transcribe cuerpos de funciones salvo el algoritmo de correlación, que no está determinado por las firmas.
