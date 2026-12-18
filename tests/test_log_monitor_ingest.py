"""Pruebas de la ingesta de syslog al pipeline de incidencias."""
import importlib.util
import json
from pathlib import Path

import fakeredis


def _modulo():
    ruta = Path(__file__).resolve().parents[1] / "scripts" / "log_monitor.py"
    spec = importlib.util.spec_from_file_location("log_monitor_ingest", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_flush_lote_archiva_y_alimenta_casos(tmp_path, monkeypatch):
    mod = _modulo()
    monkeypatch.setattr(mod, "EVENTOS_DIR", tmp_path)
    monkeypatch.setattr(mod, "EVENTOS_FILE", tmp_path / "incidents_events.jsonl")
    monkeypatch.setattr(mod, "_ARCHIVO_MES", None)
    monkeypatch.setattr(mod, "llm_habilitado", lambda: False)
    redis_client = fakeredis.FakeRedis()
    lote = [{
        "json": json.dumps({"tag": "link down", "device_name": "OLT-1",
                            "puerto": "GPON0/5"}),
        "ts": 1000.0 + i,
        "ip": "10.0.0.1",
    } for i in range(5)]

    mod.flush_lote(redis_client, lote)

    lineas = (tmp_path / "incidents_events.jsonl").read_text().splitlines()
    assert len(lineas) == 5
    assert json.loads(lineas[0])["raw"]

    from src.incidents.store import IncidentStore
    casos = IncidentStore(redis_client).list_all(10)
    assert len(casos) == 1
    assert len(casos[0].evidencia) == 5
    assert casos[0].fuentes.get("syslog") is True


def test_backfill_solo_carga_eventos_dentro_de_la_ventana(tmp_path, monkeypatch):
    """Un reinicio debe recuperar lo reciente y descartar lo viejo."""
    from datetime import datetime, timedelta

    mod = _modulo()
    monkeypatch.setattr(mod, "llm_habilitado", lambda: False)
    monkeypatch.setattr(mod, "BACKFILL_MAX_BYTES", 0)  # leer el archivo completo

    # El productor escribe hora local con sufijo +00:00: se usa hora local
    # "naive" para que la prueba refleje ese archivo real.
    ahora = datetime.now()
    viejo = (ahora - timedelta(hours=48)).isoformat()
    reciente = (ahora - timedelta(minutes=5)).isoformat()
    archivo = tmp_path / "all.jsonl"
    archivo.write_text(
        "\n".join([
            json.dumps({"timestamp": viejo, "fromip": "10.0.0.1",
                        "severity": "err", "tag": "link down",
                        "message": "evento viejo"}),
            "esto no es json",
            json.dumps({"timestamp": reciente, "fromip": "10.0.0.1",
                        "severity": "err", "tag": "link down",
                        "message": "evento reciente"}),
        ]) + "\n",
        encoding="utf-8",
    )

    redis_client = fakeredis.FakeRedis()
    insertados = mod.backfill_desde_archivo(redis_client, 60, str(archivo))

    assert insertados == 1
    miembros = redis_client.zrange("syslog:recent", 0, -1)
    assert len(miembros) == 1
    assert b"evento reciente" in miembros[0]


def test_backfill_no_encola_para_el_llm_ni_archiva(tmp_path, monkeypatch):
    """El histórico recuperado no debe inundar la cola del LLM ni re-archivarse."""
    from datetime import datetime, timedelta

    mod = _modulo()
    monkeypatch.setattr(mod, "llm_habilitado", lambda: True)
    monkeypatch.setattr(mod, "BACKFILL_MAX_BYTES", 0)
    monkeypatch.setattr(mod, "EVENTOS_DIR", tmp_path)
    monkeypatch.setattr(mod, "EVENTOS_FILE", tmp_path / "incidents_events.jsonl")

    reciente = (datetime.now() - timedelta(minutes=5)).isoformat()
    archivo = tmp_path / "all.jsonl"
    archivo.write_text(
        json.dumps({"timestamp": reciente, "fromip": "10.0.0.1",
                    "severity": "err", "tag": "link down",
                    "message": "evento"}) + "\n",
        encoding="utf-8",
    )

    redis_client = fakeredis.FakeRedis()
    mod.backfill_desde_archivo(redis_client, 60, str(archivo))

    assert redis_client.llen(mod.REDIS_QUEUE) == 0
    assert not (tmp_path / "incidents_events.jsonl").exists()


def test_backfill_es_idempotente(tmp_path, monkeypatch):
    """Re-ejecutar el backfill no debe duplicar miembros en el ZSET."""
    from datetime import datetime, timedelta

    mod = _modulo()
    monkeypatch.setattr(mod, "llm_habilitado", lambda: False)
    monkeypatch.setattr(mod, "BACKFILL_MAX_BYTES", 0)

    reciente = (datetime.now() - timedelta(minutes=5)).isoformat()
    archivo = tmp_path / "all.jsonl"
    archivo.write_text(
        json.dumps({"timestamp": reciente, "fromip": "10.0.0.1",
                    "severity": "err", "tag": "link down",
                    "message": "evento"}) + "\n",
        encoding="utf-8",
    )

    redis_client = fakeredis.FakeRedis()
    mod.backfill_desde_archivo(redis_client, 60, str(archivo))
    mod.backfill_desde_archivo(redis_client, 60, str(archivo))

    assert redis_client.zcard("syslog:recent") == 1


def test_backfill_no_duplica_evento_ya_ingestado_en_vivo(tmp_path, monkeypatch):
    """Un evento que el tail ya guardó no debe reaparecer tras reiniciar."""
    from datetime import datetime, timedelta

    mod = _modulo()
    monkeypatch.setattr(mod, "llm_habilitado", lambda: False)
    monkeypatch.setattr(mod, "BACKFILL_MAX_BYTES", 0)

    etiqueta = (datetime.now() - timedelta(minutes=1)).isoformat()
    linea = json.dumps({"timestamp": etiqueta, "fromip": "10.0.0.1",
                        "severity": "err", "tag": "link down",
                        "message": "evento en vivo"})
    archivo = tmp_path / "all.jsonl"
    archivo.write_text(linea + "\n", encoding="utf-8")

    redis_client = fakeredis.FakeRedis()
    # 1) El tail en vivo procesa la línea (score = ahora, processed_at = ahora).
    ev = mod.procesar_log(linea)
    mod.flush_lote(redis_client, [ev])
    assert redis_client.zcard("syslog:recent") == 1

    # 2) El backfill ve el mismo evento: debe respetar el mínimo ya presente.
    mod.backfill_desde_archivo(redis_client, 60, str(archivo))
    assert redis_client.zcard("syslog:recent") == 1


def test_timestamp_del_archivo_se_interpreta_en_hora_local(monkeypatch):
    """Un timestamp local etiquetado +00:00 no debe desplazarse 4 h."""
    import time
    from datetime import datetime

    mod = _modulo()
    monkeypatch.setattr(mod, "BACKFILL_TS_MODE", "local")

    etiqueta = datetime.now().strftime("%Y-%m-%dT%H:%M:%S") + "+00:00"
    epoch = mod._timestamp_a_epoch({"timestamp": etiqueta})
    assert epoch is not None
    assert abs(epoch - time.time()) < 120

    monkeypatch.setattr(mod, "BACKFILL_TS_MODE", "utc")
    epoch_utc = mod._timestamp_a_epoch({"timestamp": etiqueta})
    # En modo utc sí se respeta el offset declarado (+00:00). En un host con
    # TZ=UTC ambos modos coinciden, así que solo se exige diferencia si aplica.
    assert epoch_utc is not None
    if time.localtime().tm_gmtoff != 0:
        assert abs(epoch_utc - epoch) > 60


def test_evento_en_vivo_guarda_hora_local_sin_offset(monkeypatch):
    """El panel debe mostrar la hora local del archivo, no un +00:00 falso."""
    import time
    from datetime import datetime

    mod = _modulo()
    monkeypatch.setattr(mod, "BACKFILL_TS_MODE", "local")

    etiqueta = datetime.now().strftime("%Y-%m-%dT%H:%M:%S") + "+00:00"
    linea = json.dumps({"timestamp": etiqueta, "fromip": "10.0.0.1",
                        "severity": "err", "tag": "link down",
                        "message": "evento reciente"})

    ev = mod.procesar_log(linea)
    assert ev is not None
    guardado = json.loads(ev["json"])["timestamp"]
    assert not guardado.endswith("+00:00")
    epoch_guardado = datetime.fromisoformat(guardado).timestamp()
    assert abs(epoch_guardado - time.time()) < 120
