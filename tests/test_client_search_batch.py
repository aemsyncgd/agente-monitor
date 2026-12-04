# tests/test_client_search_batch.py
"""
Tests de ClientSearchService.find_many: busqueda multi-cliente con coste de
consultas constante respecto al numero de clientes.
"""
from src.client_search import ClientSearchService, _MAX_BATCH, _norm_mac


class CountingInflux:
    """Fake Influx que cuenta consultas y sirve filas por medicion.

    Los tags de serie se extraen del regex `onu_serial =~ /.../` para simular
    el filtrado multi-serial de una sola consulta.
    """

    def __init__(self, rows_by_measurement=None):
        self.bucket = "monitoreo"
        self.rows = {k: list(v) for k, v in (rows_by_measurement or {}).items()}
        self.queries = []

    def _serials_in_flux(self, flux):
        import re as _re
        m = _re.search(r'\["onu_serial"\] =~ /\(\?i\)\^\((.*?)\)\$?/?', flux)
        if not m:
            return None
        return {s.strip().lower() for s in m.group(1).split("|")}

    @staticmethod
    def _fields_in_flux(flux):
        """Campos pedidos: igualdad única o alternancia por regex."""
        import re as _re
        m = _re.search(r'\["_field"\] == "(\w+)"', flux)
        if m:
            return {m.group(1)}
        m = _re.search(r'\["_field"\] =~ /\^\((.*?)\)\$/', flux)
        if m:
            return {f.strip() for f in m.group(1).split("|")}
        return None

    def query(self, flux):
        import re as _re
        self.queries.append(flux)
        m = _re.search(r'\["_measurement"\] == "(\w+)"', flux)
        if not m:
            return []
        rows = self.rows.get(m.group(1), [])
        wanted = self._serials_in_flux(flux)
        fields = self._fields_in_flux(flux)
        out = []
        for r in rows:
            if wanted is not None:
                if str(r.get("onu_serial") or r.get("serial_onu") or "").lower() not in wanted:
                    continue
            if fields is not None and str(r.get("field", "")) not in fields:
                continue
            out.append(dict(r))
        return out

    def by_measurement(self, name):
        return [q for q in self.queries if f'"{name}"' in q]


class FakeWisp:
    def __init__(self, serials=None, docs=None):
        self.serial_map = {k.upper(): v for k, v in (serials or {}).items()}
        self.doc_map = {k.upper(): v for k, v in (docs or {}).items()}
        self.calls_serial = []

    def fetch_by_serial(self, serial, force=False):
        self.calls_serial.append(serial)
        return self.serial_map.get(str(serial).upper())

    def fetch_by_document(self, documento):
        return self.doc_map.get(str(documento).strip().upper())


def _enriched(serial, **kw):
    row = {
        "measurement": "clientes_enriquecidos",
        "serial_onu": serial,
        "documento": "12312803",
        "mac": "d0:59:19:7c:33:5c",
        "nap": "I00517",
        "nodo": "PRADO",
        "olt": "OLT-PRADO-1",
        "zona": "PRADO-VIDANET",
        "field": "nombre",
        "value": "PEDRO CLIENTE",
        "time": "2026-09-22T12:00:00+00:00",
    }
    row.update(kw)
    return row


def _optical(serial, field="status", value=3, **tags):
    row = {
        "measurement": "optical_power",
        "onu_serial": serial,
        "field": field,
        "value": value,
        "time": "2026-09-22T12:00:00+00:00",
        "olt_name": "OLT-PRADO-1",
        "pon_port": "GPON0/1",
    }
    row.update(tags)
    return row


def _mk(rows, serials=None, docs=None):
    influx = CountingInflux(rows)
    svc = ClientSearchService(wisp=FakeWisp(serials=serials, docs=docs),
                              influx=influx)
    return svc, influx


S1 = "ZICGCDE2F0D9"
S2 = "ZICGCDEF0002"
S3 = "ZICGCDEF0003"


class TestCamposDeContacto:
    """La ficha debe traer los datos de contacto desde Influx.

    `clientes_enriquecidos` ya contiene direccion/telefono/email, así que no
    hace falta golpear WISP por cliente: bastan las mismas consultas de siempre.
    """

    def _fila(self, serial, field, value):
        return _enriched(serial, field=field, value=value)

    def test_trae_direccion_telefono_y_email_sin_llamar_a_wisp(self):
        filas = [
            self._fila(S1, "nombre", "PEDRO CLIENTE"),
            self._fila(S1, "direccion", "CRA 45 # 12-30"),
            self._fila(S1, "telefono", "3001234567"),
            self._fila(S1, "email", "pedro@vidanet.co"),
        ]
        svc, _ = _mk({"clientes_enriquecidos": filas})
        res = svc.find_many([S1])
        ficha = res["results"][0]["ficha"]
        assert ficha["nombre"] == "PEDRO CLIENTE"
        assert ficha["direccion"] == "CRA 45 # 12-30"
        assert ficha["telefono"] == "3001234567"
        assert ficha["email"] == "pedro@vidanet.co"

    def test_no_hace_llamadas_wisp_por_cliente(self):
        filas = [self._fila(S1, "nombre", "PEDRO")]
        svc, _ = _mk({"clientes_enriquecidos": filas})
        svc.find_many([S1, S2, S3])
        assert svc.wisp.calls_serial == [], (
            "el batch no debe generar una llamada WISP por cliente")

    def test_el_analisis_de_grupo_conserva_el_telefono(self):
        filas = [self._fila(S1, "nombre", "PEDRO"),
                 self._fila(S1, "telefono", "3001234567")]
        svc, _ = _mk({"clientes_enriquecidos": filas,
                      "optical_power": [_optical(S1, "status", 4)]})
        grp = svc.group_analysis(serials=[S1])
        assert grp["total"] == 1
        assert grp["afectados"][0]["telefono"] == "3001234567"

    def test_una_busqueda_por_nombre_tambien_trae_el_telefono(self):
        filas = [self._fila(S1, "nombre", "PEDRO JOSE MALDONADO"),
                 self._fila(S1, "telefono", "3001234567")]
        svc, _ = _mk({"clientes_enriquecidos": filas})
        res = svc.find_many(["PEDRO JOSE MALDONADO"])
        assert res["found"] == 1
        assert res["results"][0]["ficha"]["telefono"] == "3001234567"

    def test_nombre_con_espacios_como_unico_termino(self):
        """Regresión: el literal de búsqueda no puede escapar los espacios.

        `re.escape` convertía "PEDRO JOSE" en "PEDRO\\ JOSE", que no coincide
        con ningún valor, así que buscar sólo por nombre no encontraba nada.
        """
        filas = [self._fila(S1, "nombre", "PEDRO JOSE MALDONADO FIGUEROA")]
        svc, _ = _mk({"clientes_enriquecidos": filas})
        res = svc.find_many(["PEDRO JOSE MALDONADO"])
        assert res["found"] == 1
        assert res["results"][0]["ficha"]["serial_onu"] == S1
        # El término buscado debe llegar literal al flux, sin escapes.
        buscada = [q for q in svc.influx.queries if "strings" in q]
        assert buscada, "no se generó la consulta por nombre"
        assert "pedro jose maldonado" in buscada[0]
        assert "pedro\\ jose" not in buscada[0]

    def test_nombre_con_comilla_no_rompe_el_flux(self):
        filas = [self._fila(S1, "nombre", "ANA MARIA DE LOS SANTOS")]
        svc, _ = _mk({"clientes_enriquecidos": filas})
        svc.find_many(['ANA "LAURA" SANTOS'])
        buscada = [q for q in svc.influx.queries if "strings" in q]
        assert buscada, "no se generó la consulta por nombre"
        assert '\\"laura\\"' in buscada[0]


class TestCosteConstante:
    def test_consultas_no_crecen_con_el_numero_de_clientes(self):
        uno, i1 = _mk({"clientes_enriquecidos": [_enriched(S1)]},
                      serials={S1: {"nombre": "PEDRO", "serial_onu": S1}})
        uno.find_many([S1])
        q_uno = len(i1.queries)

        tres, i3 = _mk(
            {"clientes_enriquecidos": [_enriched(S1, documento="111"),
                                       _enriched(S2, documento="222"),
                                       _enriched(S3, documento="333")]},
            serials={S1: {"serial_onu": S1}, S2: {"serial_onu": S2},
                     S3: {"serial_onu": S3}},
        )
        tres.find_many([S1, S2, S3])

        assert len(i3.queries) == q_uno, (
            f"3 clientes usaron {len(i3.queries)} consultas vs "
            f"{q_uno} para 1 cliente")

    def test_usa_una_sola_consulta_optica_multiserial(self):
        svc, influx = _mk(
            {"clientes_enriquecidos": [_enriched(S1), _enriched(S2)],
             "optical_power": [_optical(S1, "status", 3),
                               _optical(S1, "rx_power", -25.37),
                               _optical(S2, "status", 4),
                               _optical(S2, "rx_power", -40.0)]},
            serials={S1: {"serial_onu": S1}, S2: {"serial_onu": S2}},
        )
        svc.find_many([S1, S2])
        # etapa "ultima observacion fisica": una sola consulta para ambos seriales
        opt = [q for q in influx.by_measurement("optical_power")
               if 'r["_field"] =~ /^(status|rx_power|tx_power)$/' in q]
        assert len(opt) == 1
        assert S1 in opt[0] and S2 in opt[0]

    def test_deduplica_consultas_repetidas(self):
        svc, influx = _mk({"clientes_enriquecidos": [_enriched(S1)]},
                          serials={S1: {"serial_onu": S1}})
        res = svc.find_many([S1, S1, S1])
        assert res["total"] == 1
        # Lote deduplicado: el número de consultas es constante (enriquecidos,
        # chequeo RouterOS, FDB, óptico, infra y respaldo), no 3x por cliente.
        assert len([c for c in influx.queries]) <= 6

    def test_limita_el_lote_al_tope(self):
        serials = {f"ZICGC{i:04d}": {"serial_onu": f"ZICGC{i:04d}"}
                   for i in range(_MAX_BATCH + 12)}
        rows = {"clientes_enriquecidos": [_enriched(s) for s in serials]}
        svc, _ = _mk(rows, serials=serials)
        res = svc.find_many(list(serials))
        assert res["truncated"] is True
        assert len(res["results"]) == _MAX_BATCH


class TestResolucionMultiple:
    def test_resuelve_por_serial_documento_mac_y_nombre(self):
        svc, _ = _mk(
            {"clientes_enriquecidos": [
                _enriched(S1, documento="12312803", mac="D0:59:19:7C:33:5C",
                          nombre="PEDRO JOSE MALDONADO"),
            ]},
            serials={S1: {"serial_onu": S1, "nombre": "PEDRO JOSE MALDONADO"}},
        )
        res = svc.find_many([S1, "12312803", "d0:59:19:7c:33:5c", "PEDRO JOSE"])
        assert res["found"] >= 1
        assert res["results"][0]["ficha"]["serial_onu"] == S1

    def test_marca_no_encontrados_sin_romper(self):
        svc, _ = _mk({"clientes_enriquecidos": [_enriched(S1)]},
                     serials={S1: {"serial_onu": S1}})
        res = svc.find_many([S1, "NOEXISTE-XYZ"])
        encontrados = [r for r in res["results"] if r["found"]]
        no_encontrados = [r for r in res["results"] if not r["found"]]
        assert len(encontrados) == 1
        assert len(no_encontrados) == 1
        assert no_encontrados[0]["query"] == "NOEXISTE-XYZ"

    def test_serial_solo_optico_aun_se_reporta(self):
        """Un serial presente en optical_power pero no en la base enriquecida
        debe mostrarse igual: el estado óptico es evidencia suficiente."""
        svc, _ = _mk(
            {"clientes_enriquecidos": [],
             "optical_power": [_optical(S1, "status", 4),
                               _optical(S1, "rx_power", -38.5)]},
        )
        res = svc.find_many([S1])
        assert res["found"] == 1
        ficha = res["results"][0]["ficha"]
        assert ficha["serial_onu"] == S1
        assert ficha["estado_onu"] == 4
        assert ficha["rx_power"] == -38.5
        assert ficha["olt"] == "OLT-PRADO-1"


class TestContenidoFicha:
    def test_ficha_incluye_olt_pon_serial_nap_estado_rx_tx(self):
        svc, _ = _mk(
            {"clientes_enriquecidos": [_enriched(S1)],
             "optical_power": [_optical(S1, "status", 3),
                               _optical(S1, "rx_power", -25.37),
                               _optical(S1, "tx_power", 2.17)]},
            serials={S1: {"serial_onu": S1, "nombre": "PEDRO"}},
        )
        ficha = svc.find_many([S1])["results"][0]["ficha"]
        assert ficha["olt"] == "OLT-PRADO-1"
        assert ficha["pon_port"] == "GPON0/1"
        assert ficha["serial_onu"] == S1
        assert ficha["nap"] == "I00517"
        assert ficha["estado_onu"] == 3
        assert ficha["rx_power"] == -25.37
        assert ficha["tx_power"] == 2.17

    def test_no_consulta_mac_ni_location_por_cliente(self):
        """La MAC se resuelve con UNA consulta a `onu_mac` por lote, no una
        por cliente; `onu_location` ya no se usa (su último MAC es ruido)."""
        svc, influx = _mk(
            {"clientes_enriquecidos": [_enriched(S1), _enriched(S2),
                                       _enriched(S3)],
             "optical_power": [_optical(S1), _optical(S2), _optical(S3)]},
            serials={S1: {"serial_onu": S1}, S2: {"serial_onu": S2},
                     S3: {"serial_onu": S3}},
        )
        svc.find_many([S1, S2, S3])
        assert influx.by_measurement("onu_location") == []
        assert len(influx.by_measurement("onu_mac")) == 1


class TestHistorico30d:
    def test_incluye_historico_por_defecto(self):
        svc, _ = _mk(
            {"clientes_enriquecidos": [_enriched(S1)],
             "optical_power": [
                 _optical(S1, "status", 3, time="2026-09-24T12:00:00+00:00"),
                 _optical(S1, "status", 4, time="2026-09-22T06:00:00+00:00"),
                 _optical(S1, "status", 4, time="2026-09-22T18:00:00+00:00"),
             ]},
            serials={S1: {"serial_onu": S1}},
        )
        hist = svc.find_many([S1])["results"][0]["historico_30d"]
        assert hist["muestras_offline"] == 2
        assert hist["ultimo_down"] == "2026-09-22T18:00:00+00:00"

    def test_historico_ausente_no_rompe(self):
        svc, _ = _mk({"clientes_enriquecidos": [_enriched(S1)],
                      "optical_power": [_optical(S1)]},
                     serials={S1: {"serial_onu": S1}})
        hist = svc.find_many([S1])["results"][0]["historico_30d"]
        assert hist["muestras_offline"] == 0


def _ping(name, field, value, time="2026-09-22T12:00:00+00:00"):
    return {"measurement": "ping_check", "field": field, "value": value,
            "name": name, "ip": "10.0.0.9", "type": "olt", "time": time}


class TestInfraestructura:
    def test_incluye_ping_de_infraestructura_relacionada(self):
        svc, influx = _mk(
            {"clientes_enriquecidos": [_enriched(S1)],
             "optical_power": [_optical(S1)],
             "ping_check": [
                 {"measurement": "ping_check", "field": "status", "value": 1,
                  "name": "OLT-PRADO-1", "ip": "10.0.0.9", "type": "olt",
                  "time": "2026-09-22T12:00:00+00:00"},
             ]},
            serials={S1: {"serial_onu": S1}},
        )
        res = svc.find_many([S1])
        infra = res["results"][0]["infraestructura"]
        assert any(d["name"] == "OLT-PRADO-1" for d in infra)
        assert len(influx.by_measurement("ping_check")) <= 1

    def test_expone_latencia_perdida_y_downtime(self):
        """`ping_check` guarda 10 campos; el detalle debe exponer los
        operativos, no sólo si la entidad responde."""
        svc, _ = _mk(
            {"clientes_enriquecidos": [_enriched(S1)],
             "optical_power": [_optical(S1)],
             "ping_check": [
                 _ping("OLT-PRADO-1", "status", 1),
                 _ping("OLT-PRADO-1", "latency_ms_avg", 4.2),
                 _ping("OLT-PRADO-1", "latency_ms_max", 9.7),
                 _ping("OLT-PRADO-1", "packet_loss_pct", 12.5),
                 _ping("OLT-PRADO-1", "downtime_seconds", 90.0),
             ]},
            serials={S1: {"serial_onu": S1}},
        )
        infra = svc.find_many([S1])["results"][0]["infraestructura"]
        d = next(x for x in infra if x["name"] == "OLT-PRADO-1")
        assert d["latencia_ms"] == 4.2
        assert d["latencia_max_ms"] == 9.7
        assert d["perdida_pct"] == 12.5
        assert d["downtime_s"] == 90.0
        assert d["estado_ping"] == "up"

    def test_agrupa_por_entidad_y_no_por_campo(self):
        """Cada entidad debe salir una sola vez, no una por cada field."""
        svc, _ = _mk(
            {"clientes_enriquecidos": [_enriched(S1)],
             "optical_power": [_optical(S1)],
             "ping_check": [_ping("OLT-PRADO-1", f, v) for f, v in
                           (("status", 1), ("latency_ms_avg", 4.2),
                            ("packet_loss_pct", 0.0))]},
            serials={S1: {"serial_onu": S1}},
        )
        infra = svc.find_many([S1])["results"][0]["infraestructura"]
        assert [x["name"] for x in infra].count("OLT-PRADO-1") == 1

    def test_campos_ausentes_no_rompen(self):
        """Un ping antiguo sin latencia debe salir, no reventar."""
        svc, _ = _mk(
            {"clientes_enriquecidos": [_enriched(S1)],
             "optical_power": [_optical(S1)],
             "ping_check": [_ping("OLT-PRADO-1", "status", 0)]},
            serials={S1: {"serial_onu": S1}},
        )
        infra = svc.find_many([S1])["results"][0]["infraestructura"]
        d = next(x for x in infra if x["name"] == "OLT-PRADO-1")
        assert d["estado_ping"] == "down"
        assert d["latencia_ms"] is None
        assert d["perdida_pct"] is None


class TestMacCaseInsensitive:
    def test_serial_by_mac_encuentra_mac_en_mayusculas(self):
        svc, _ = _mk({"onu_mac": [
            {"measurement": "onu_mac", "field": "onu_serial", "value": S1,
             "mac": "D0:59:19:7C:33:5C"},
        ]})
        assert svc._serial_by_mac("d0:59:19:7c:33:5c") == S1

    def test_serial_by_mac_acepta_ambas_casos(self):
        svc, _ = _mk({"onu_mac": [
            {"measurement": "onu_mac", "field": "onu_serial", "value": S1,
             "mac": "D0:59:19:7C:33:5C"},
        ]})
        assert svc._serial_by_mac("D0:59:19:7C:33:5C") == S1
        assert svc._serial_by_mac("d0:59:19:7c:33:5c") == S1


class TestEntradasInvalidas:
    def test_ignora_entradas_vacias(self):
        svc, _ = _mk({"clientes_enriquecidos": [_enriched(S1)]},
                     serials={S1: {"serial_onu": S1}})
        res = svc.find_many(["", "   ", S1])
        assert res["total"] == 1

    def test_lista_via_no_revienta(self):
        svc, _ = _mk({"clientes_enriquecidos": []})
        res = svc.find_many([])
        assert res["results"] == []
        assert res["total"] == 0


class TestSegundaPasada168h:
    """find_many reintenta a 168h los identificadores sin PII."""

    def test_identificador_sin_fila_se_reintenta_a_168h(self, monkeypatch):
        svc, _ = _mk({"clientes_enriquecidos": []})
        hours_seen = []

        def fake(idents, mac_q, hours):
            hours_seen.append(hours)
            if hours >= 168 and S1 in idents:
                return [_enriched(S1, nombre="PEDRO JOSE")]
            return []

        monkeypatch.setattr(svc, "_enriched_by_ident", fake)
        res = svc.find_many([S1])
        assert 24 in hours_seen and 168 in hours_seen
        assert res["results"][0]["found"] == 1

    def test_identificador_resuelto_con_nombre_no_reintenta(self, monkeypatch):
        svc, _ = _mk({"clientes_enriquecidos": [_enriched(S1)]},
                     serials={S1: {"serial_onu": S1}})
        hours_seen = []

        def fake(idents, mac_q, hours):
            hours_seen.append(hours)
            return [_enriched(S1)]

        monkeypatch.setattr(svc, "_enriched_by_ident", fake)
        svc.find_many([S1])
        assert hours_seen == [24]

    def test_nombre_no_se_reescanea_a_168h(self, monkeypatch):
        """Los nombres sólo se consultan a 24h (containsStr = scan caro)."""
        svc, _ = _mk({"clientes_enriquecidos": []})
        hours_seen = []

        def fake_name(names, hours):
            hours_seen.append(hours)
            return []

        monkeypatch.setattr(svc, "_enriched_by_name", fake_name)
        svc.find_many(["PEDRO JOSE"])
        assert hours_seen == [24]


MAC_KARELIS = "94:FF:61:4B:4E:45"


def _wisp_user(usuario, serial, documento, nombre="CLIENTE PRUEBA"):
    """Fila de wisp_clients: aquí está el tag usuario_pppoe con datos reales."""
    return {
        "measurement": "wisp_clients",
        "serial_onu": serial,
        "documento": documento,
        "usuario_pppoe": usuario,
        "field": "nombre",
        "value": nombre,
        "time": "2026-11-23T10:00:00+00:00",
    }


class TestResolucionMac:
    """Una MAC no identifica a un cliente: es una tabla FDB muchos-a-muchos."""

    def test_mac_compartida_no_devuelve_cliente_arbitrario(self):
        svc, _ = _mk({"clientes_enriquecidos": [
            _enriched(S1, mac=MAC_KARELIS, nombre="KARELIS YAQUELIN PADRON ZAMBRANO"),
            _enriched(S2, mac=MAC_KARELIS, nombre="ELVIS DAVID MOLINA GARBAN"),
        ]})
        res = svc.find_many([MAC_KARELIS])["results"][0]
        assert res["found"] is False
        assert res["ficha"] is None
        assert res["motivo"] == "mac_ambigua"
        assert res["candidatos"] == 2

    def test_mac_unica_devuelve_cliente_correcto(self):
        svc, _ = _mk({"clientes_enriquecidos": [
            _enriched(S1, mac=MAC_KARELIS, nombre="KARELIS YAQUELIN PADRON ZAMBRANO"),
        ]})
        res = svc.find_many([MAC_KARELIS])["results"][0]
        assert res["found"] is True
        assert res["ficha"]["serial_onu"] == S1

    def test_mikrotik_gana_sobre_fdb_ambigua(self):
        svc, _ = _mk({
            "clientes_enriquecidos": [
                _enriched(S2, mac=MAC_KARELIS, usuario_pppoe="elvism"),
                _enriched(S1, mac=MAC_KARELIS, usuario_pppoe="karelisp"),
            ],
            "routeros_pppoe": [
                {"measurement": "routeros_pppoe", "field": "mac_address",
                 "value": "94ff614b4e45", "username": "karelisp",
                 "time": "2026-11-23T10:00:00+00:00"},
            ],
            "wisp_clients": [_wisp_user("karelisp", S1, "V-11111111")],
            "onu_mac": [
                {"measurement": "onu_mac", "field": "onu_serial", "value": S2,
                 "mac": MAC_KARELIS},
                {"measurement": "onu_mac", "field": "onu_serial", "value": S1,
                 "mac": MAC_KARELIS},
            ],
        })
        res = svc.find_many([MAC_KARELIS])["results"][0]
        assert res["found"] is True
        assert res["ficha"]["serial_onu"] == S1

    def test_find_por_mac_ambigua_devuelve_motivo(self):
        svc, _ = _mk({"clientes_enriquecidos": [
            _enriched(S1, mac=MAC_KARELIS),
            _enriched(S2, mac=MAC_KARELIS),
        ]})
        res = svc.find(mac=MAC_KARELIS)
        assert res["found"] is False
        assert res["ficha"] is None
        assert res["motivo"] == "mac_ambigua"

    def test_serial_by_mac_con_fdb_ambigua_devuelve_none(self):
        svc, _ = _mk({"onu_mac": [
            {"measurement": "onu_mac", "field": "onu_serial", "value": S1,
             "mac": MAC_KARELIS},
            {"measurement": "onu_mac", "field": "onu_serial", "value": S2,
             "mac": MAC_KARELIS},
        ]})
        assert svc._serial_by_mac(MAC_KARELIS) is None

    def test_mac_por_fdb_marca_sin_credencial(self):
        """Sin API de RouterOS el cruce por FDB es degradado, no autoritativo."""
        svc, _ = _mk({"clientes_enriquecidos": [
            _enriched(S1, mac=MAC_KARELIS,
                      value="KARELIS YAQUELIN PADRON ZAMBRANO"),
        ]})
        res = svc.find_many([MAC_KARELIS])["results"][0]
        assert res["found"] is True
        assert res["advertencia"] == "sin_credencial"

    def test_find_por_mac_fdb_marca_sin_credencial(self):
        svc, _ = _mk({"clientes_enriquecidos": [
            _enriched(S1, mac=MAC_KARELIS,
                      value="KARELIS YAQUELIN PADRON ZAMBRANO"),
        ]})
        res = svc.find(mac=MAC_KARELIS)
        assert res["found"] is True
        assert res["advertencia"] == "sin_credencial"

    def test_mac_por_mikrotik_no_marca_sin_credencial(self):
        svc, _ = _mk({
            "clientes_enriquecidos": [
                _enriched(S1, mac=MAC_KARELIS, usuario_pppoe="karelisp",
                          value="KARELIS YAQUELIN PADRON ZAMBRANO"),
            ],
            "routeros_pppoe": [
                {"measurement": "routeros_pppoe", "field": "mac_address",
                 "value": "94ff614b4e45", "username": "karelisp"},
            ],
            "wisp_clients": [_wisp_user("karelisp", S1, "V-11111111")],
        })
        res = svc.find_many([MAC_KARELIS])["results"][0]
        assert res["found"] is True
        assert "advertencia" not in res

    # Regresión: la MAC PPPoE se resuelve por usuario, no por la FDB ruidosa.
    def test_mac_real_adrianny_resuelve_por_usuario_en_wisp_clients(self):
        mac, serial = "00:EB:D8:0F:B4:93", "VSOL00E58F09"
        svc, _ = _mk(self._caso_pppoe(
            mac, "adriannyb", serial, "18586733",
            "ADRIANNY DEL VALLE BOLAÑOS RONDON"))
        res = svc.find_many([mac])["results"][0]
        assert res["found"] is True
        assert res["ficha"]["serial_onu"] == serial
        assert res["ficha"]["documento"] == "18586733"
        assert res["ficha"]["nombre"] == "ADRIANNY DEL VALLE BOLAÑOS RONDON"
        assert "advertencia" not in res

    def test_mac_real_corina_resuelve_por_usuario_en_wisp_clients(self):
        mac, serial = "94:FF:61:64:C6:95", "CMDCB00A2497"
        svc, _ = _mk(self._caso_pppoe(
            mac, "corinaq", serial, "27117346",
            "CORINA DEL VALLE QUIARO CHAVEZ"))
        res = svc.find_many([mac])["results"][0]
        assert res["found"] is True
        assert res["ficha"]["serial_onu"] == serial
        assert res["ficha"]["documento"] == "27117346"
        assert "advertencia" not in res

    def test_usuario_pppoe_con_dos_seriales_no_elige_arbitrariamente(self):
        mac = "00:EB:D8:0F:B4:93"
        svc, _ = _mk({
            "clientes_enriquecidos": [
                _enriched(S1, value="CLIENTE UNO"),
                _enriched(S2, value="CLIENTE DOS"),
            ],
            "routeros_pppoe": [
                {"measurement": "routeros_pppoe", "field": "mac_address",
                 "value": _norm_mac(mac), "username": "compartido"},
            ],
            "wisp_clients": [
                _wisp_user("compartido", S1, "V-11111111"),
                _wisp_user("compartido", S2, "V-22222222"),
            ],
            "onu_mac": [
                {"measurement": "onu_mac", "field": "onu_serial", "value": S1,
                 "mac": mac},
                {"measurement": "onu_mac", "field": "onu_serial", "value": S2,
                 "mac": mac},
            ],
        })
        res = svc.find_many([mac])["results"][0]
        assert res["found"] is False
        assert res["ficha"] is None

    @staticmethod
    def _caso_pppoe(mac, usuario, serial, documento, nombre):
        return {
            "clientes_enriquecidos": [
                _enriched(serial, documento=documento,
                          mac="48:35:2e:38:cd:39", value=nombre),
            ],
            "routeros_pppoe": [
                {"measurement": "routeros_pppoe", "field": "mac_address",
                 "value": _norm_mac(mac), "username": usuario,
                 "time": "2026-11-23T10:00:00+00:00"},
            ],
            "wisp_clients": [_wisp_user(usuario, serial, documento, nombre)],
            "onu_mac": [
                {"measurement": "onu_mac", "field": "onu_serial", "value": S1,
                 "mac": mac},
                {"measurement": "onu_mac", "field": "onu_serial", "value": S2,
                 "mac": mac},
            ],
        }

    # Regresión: la ambigüedad de la MAC no debe contaminar otras búsquedas.
    def test_serial_karelis_no_afectado_por_ambiguedad_mac(self):
        karelis = "CMDCB00ACA31"
        elvis = "ADCGC46B2CBB"
        svc, _ = _mk({"clientes_enriquecidos": [
            _enriched(karelis, mac=MAC_KARELIS,
                      value="KARELIS YAQUELIN PADRON ZAMBRANO"),
            _enriched(elvis, mac=MAC_KARELIS,
                      value="ELVIS DAVID MOLINA GARBAN"),
        ]})
        res = svc.find_many([karelis])["results"][0]
        assert res["found"] is True
        assert res["ficha"]["serial_onu"] == karelis
        assert res["ficha"]["nombre"] == "KARELIS YAQUELIN PADRON ZAMBRANO"

    def test_serial_elvis_no_afectado_por_ambiguedad_mac(self):
        karelis = "CMDCB00ACA31"
        elvis = "ADCGC46B2CBB"
        svc, _ = _mk({"clientes_enriquecidos": [
            _enriched(karelis, mac=MAC_KARELIS,
                      value="KARELIS YAQUELIN PADRON ZAMBRANO"),
            _enriched(elvis, mac=MAC_KARELIS,
                      value="ELVIS DAVID MOLINA GARBAN"),
        ]})
        res = svc.find_many([elvis])["results"][0]
        assert res["found"] is True
        assert res["ficha"]["serial_onu"] == elvis
        assert res["ficha"]["nombre"] == "ELVIS DAVID MOLINA GARBAN"

    def test_documento_y_nombre_ignoran_ambiguedad_mac(self):
        svc, _ = _mk(
            {"clientes_enriquecidos": [
                _enriched(S1, mac=MAC_KARELIS, documento="V-11111111",
                          value="KARELIS YAQUELIN PADRON ZAMBRANO"),
                _enriched(S2, mac=MAC_KARELIS, documento="V-22222222",
                          value="ELVIS DAVID MOLINA GARBAN"),
            ]},
            docs={"V-22222222": {"serial_onu": S2,
                                 "nombre": "ELVIS DAVID MOLINA GARBAN"}},
        )
        por_doc = svc.find_many(["V-22222222"])["results"][0]
        assert por_doc["found"] is True
        assert por_doc["ficha"]["serial_onu"] == S2
        por_nombre = svc.find_many(["ELVIS DAVID MOLINA GARBAN"])["results"][0]
        assert por_nombre["found"] is True
        assert por_nombre["ficha"]["serial_onu"] == S2


def test_optical_batch_una_sola_fila_por_serial():
    # Mismo serial en dos OLTs; _optical_by_serials debe devolver
    # olt_name del punto más reciente, sin mezclar rx_power del otro.
    rows = [_optical(S1, field="status", value=6, time="2026-11-30T16:12:02+00:00",
                     olt_name="CIUDAD-ALIANZA-1", rx_power=-25.0),
            _optical(S1, field="status", value=3, time="2026-11-30T15:42:34+00:00",
                     olt_name="OLT-NARANJILLOS-2", rx_power=-14.0)]
    svc, _ = _mk({"optical_power": rows})
    got = svc._optical_by_serials([S1])
    assert got[S1]["olt_name"] == "CIUDAD-ALIANZA-1"
    assert got[S1]["rx_power"] == -25.0



MAC_DOMINANTE = "6C:68:A4:50:2A:E7"


def _fdb(serial, mac, ts="2026-11-30T10:00:00+00:00"):
    """Punto de la FDB de la OLT: serial aprendido detrás de una MAC."""
    return {"measurement": "onu_mac", "field": "onu_serial", "value": serial,
            "mac": mac, "time": ts}


class TestMacDominanteFdb:
    """La FDB es muchos-a-muchos; el serial/MAC real es el que más se repite.

    Regresión del bug reportado: una MAC compartida resolvía al cliente cuyo
    registro era el último, no al dueño real de la MAC.
    """

    def test_serial_por_mac_elige_al_dominante_no_al_ultimo(self):
        svc, _ = _mk({"onu_mac": [
            _fdb(S1, MAC_DOMINANTE, "2026-11-30T10:00:00+00:00"),
            _fdb(S1, MAC_DOMINANTE, "2026-11-30T11:00:00+00:00"),
            _fdb(S1, MAC_DOMINANTE, "2026-11-30T12:00:00+00:00"),
            _fdb(S2, MAC_DOMINANTE, "2026-11-30T13:00:00+00:00"),
        ]})
        assert svc._serials_por_mac_olt(MAC_DOMINANTE) == [S1]

    def test_empate_en_el_primer_puesto_no_resuelve(self):
        svc, _ = _mk({"onu_mac": [
            _fdb(S1, MAC_DOMINANTE),
            _fdb(S2, MAC_DOMINANTE),
        ]})
        assert set(svc._serials_por_mac_olt(MAC_DOMINANTE)) == {S1, S2}
        assert svc._serial_by_mac(MAC_DOMINANTE) is None

    def test_olt_gana_sobre_enriquecidos_ruidosos(self):
        svc, _ = _mk({
            "clientes_enriquecidos": [_enriched(S2, mac=MAC_DOMINANTE)],
            "onu_mac": ([_fdb(S1, MAC_DOMINANTE)] * 3
                        + [_fdb(S2, MAC_DOMINANTE)]),
        })
        assert svc._serials_por_mac(MAC_DOMINANTE) == [S1]

    def test_mac_por_serial_elige_la_dominante(self):
        svc, _ = _mk({"onu_mac": (
            [_fdb(S1, "aa:bb:cc:dd:ee:01")] * 3
            + [_fdb(S1, "aa:bb:cc:dd:ee:02")]
        )})
        assert svc._mac_by_serial(S1) == "aa:bb:cc:dd:ee:01"

    def test_find_many_por_mac_completa_nombre_desde_wisp(self):
        svc, _ = _mk({
            "onu_mac": ([_fdb(S1, MAC_DOMINANTE)] * 3
                        + [_fdb(S2, MAC_DOMINANTE)]),
        }, serials={S1: {"serial_onu": S1,
                         "nombre": "JOSE MISAEL CAZORLA TOVAR",
                         "documento": "12312803"}})
        res = svc.find_many([MAC_DOMINANTE])["results"][0]
        assert res["found"] is True
        assert res["ficha"]["serial_onu"] == S1
        assert res["ficha"]["nombre"] == "JOSE MISAEL CAZORLA TOVAR"
        assert res["ficha"]["mac"] == "6c:68:a4:50:2a:e7"

    def test_find_many_por_serial_completa_la_mac(self):
        svc, _ = _mk({
            "onu_mac": ([_fdb(S1, "80:af:ca:04:e6:11")] * 3
                        + [_fdb(S1, "48:35:2e:44:17:21")]),
            "optical_power": [_optical(S1)],
        }, serials={S1: {"serial_onu": S1, "nombre": "YETHSIKAS", "mac": ""}})
        res = svc.find_many([S1])["results"][0]
        assert res["found"] is True
        assert res["ficha"]["mac"] == "80:af:ca:04:e6:11"
        assert res["ficha"]["nombre"] == "YETHSIKAS"

    def test_find_many_por_serial_prefiere_mac_fdb_sobre_tag_ruidoso(self):
        """El tag `mac` de enriquecidos es FDB sin agregar; gana la dominante."""
        svc, _ = _mk({
            "clientes_enriquecidos": [_enriched(S1, mac="00:eb:d8:41:90:19")],
            "onu_mac": ([_fdb(S1, "1c:ef:03:c7:c6:99")] * 3
                        + [_fdb(S1, "00:eb:d8:41:90:19")]),
            "optical_power": [_optical(S1)],
        })
        res = svc.find_many([S1])["results"][0]
        assert res["found"] is True
        assert res["ficha"]["mac"] == "1c:ef:03:c7:c6:99"
