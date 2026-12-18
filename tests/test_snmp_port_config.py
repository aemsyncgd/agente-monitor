# tests/test_snmp_port_config.py
#
# Puerto SNMP configurable por dispositivo (default 161, retrocompatible).

import pytest

from src.config_ia import MikroTikDevice, OLTDevice


def test_olt_snmp_port_defaults_161():
    assert OLTDevice().snmp_port == 161


def test_mt_snmp_port_defaults_161():
    assert MikroTikDevice().snmp_port == 161


def test_olt_snmp_port_roundtrip():
    olt = OLTDevice.from_dict({"ip": "172.16.126.2", "snmp_port": 1161})
    assert olt.snmp_port == 1161
    assert olt.to_dict()["snmp_port"] == 1161


def test_mt_snmp_port_roundtrip():
    mt = MikroTikDevice.from_dict({"ip": "1.1.1.1", "snmp_port": 1161})
    assert mt.snmp_port == 1161
    assert mt.to_dict()["snmp_port"] == 1161


@pytest.mark.parametrize("bad", ["abc", None, "", 70000, 0, -5, 1.5])
def test_snmp_port_invalid_yaml_falls_back_161(bad):
    assert OLTDevice.from_dict({"ip": "1.1.1.1", "snmp_port": bad}).snmp_port == 161
    assert MikroTikDevice.from_dict({"ip": "1.1.1.1", "snmp_port": bad}).snmp_port == 161


def test_snmp_port_valid_yaml_is_kept():
    assert OLTDevice.from_dict({"ip": "1.1.1.1", "snmp_port": "1161"}).snmp_port == 1161


def _manager(tmp_path):
    from src.config_manager import ConfigManager
    config_path = tmp_path / "config.yaml"
    config_path.write_text("{}\n", encoding="utf-8")
    return ConfigManager(str(config_path), str(tmp_path / "nodes.yaml"))


def test_config_manager_roundtrip_snmp_port(tmp_path):
    from src.config_ia import Node
    mgr = _manager(tmp_path)
    node = Node(name="T", olts=[
        OLTDevice(ip="172.16.126.2", hostname="SIM", community="public", snmp_port=1161)
    ])
    mgr.add_node(node)

    loaded = _manager(tmp_path)
    assert loaded.get_olt_by_ip("172.16.126.2").snmp_port == 1161


def test_config_manager_update_olt_snmp_port(tmp_path):
    from src.config_ia import Node
    path_mgr = _manager(tmp_path)
    path_mgr.add_node(Node(name="T", olts=[OLTDevice(ip="1.2.3.4", hostname="X")]))

    mgr = _manager(tmp_path)
    assert mgr.update_olt("1.2.3.4", {"snmp_port": 1161}) is True
    assert mgr.get_olt_by_ip("1.2.3.4").snmp_port == 1161

    reloaded = _manager(tmp_path)
    assert reloaded.get_olt_by_ip("1.2.3.4").snmp_port == 1161


def test_config_manager_update_mikrotik_snmp_port(tmp_path):
    from src.config_ia import Node
    mgr = _manager(tmp_path)
    mgr.add_node(Node(name="T", mikrotiks=[MikroTikDevice(ip="1.2.3.5", hostname="Y")]))

    assert mgr.update_mikrotik("1.2.3.5", {"snmp_port": 1161}) is True
    assert mgr.get_mikrotik_by_ip("1.2.3.5").snmp_port == 1161


def test_add_olt_persists_snmp_port(tmp_path):
    import asyncio
    from unittest.mock import patch
    from src.config_ia import Node
    from src.api.routes.nodes import OLTCreate, add_olt_to_node

    mgr = _manager(tmp_path)
    mgr.add_node(Node(name="NODO TESORO"))
    data = OLTCreate(
        ip="172.16.126.2", hostname="OLT-PRUEBAS-1", community="public",
        modelo="V1600G1", pon_count=8, snmp_port=1161, descripcion="OLT-PRUEBAS"
    )
    with patch("src.api.routes.nodes.get_config_manager", return_value=mgr):
        resp = asyncio.run(add_olt_to_node("NODO TESORO", data))

    assert resp.snmp_port == 1161
    assert _manager(tmp_path).get_olt_by_ip("172.16.126.2").snmp_port == 1161


def test_update_olt_persists_snmp_port(tmp_path):
    import asyncio
    from unittest.mock import patch
    from src.api.routes.nodes import OLTUpdate, update_olt

    mgr = _manager(tmp_path)
    mgr.add_node(_olt_node(tmp_path))
    with patch("src.api.routes.nodes.get_config_manager", return_value=mgr):
        resp = asyncio.run(update_olt("172.16.126.2", OLTUpdate(snmp_port=1162)))

    assert resp.snmp_port == 1162
    assert _manager(tmp_path).get_olt_by_ip("172.16.126.2").snmp_port == 1162


def _olt_node(tmp_path):
    from src.config_ia import Node
    return Node(name="NODO TESORO", olts=[
        OLTDevice(ip="172.16.126.2", hostname="OLT-PRUEBAS-1", community="public", snmp_port=1161)
    ])


def test_olt_config_snmp_port_default_161():
    from src.collectors.olt_collector import OltConfig
    assert OltConfig(ip="1.1.1.1", community="public", hostname="X").snmp_port == 161


def test_mikrotik_config_snmp_port_default_161():
    from src.collectors.mikrotik_collector import MikroTikConfig
    assert MikroTikConfig(ip="1.1.1.1", community="public", hostname="X").snmp_port == 161


def test_olt_collector_bulkwalk_uses_configured_snmp_port():
    import asyncio
    from unittest.mock import patch
    from src.collectors.olt_collector import OltConfig, OltCollector

    captured = {}

    class _FakeProc:
        async def wait(self):
            return 0

    def _fake_exec(*args, **kwargs):
        captured["args"] = args
        return _FakeProc()

    cfg = OltConfig(ip="172.16.126.2", community="public", hostname="X", snmp_port=1161)
    collector = OltCollector(config=cfg)
    with patch("src.collectors.olt_collector.asyncio.create_subprocess_exec",
               side_effect=_fake_exec):
        asyncio.run(collector._subprocess_bulkwalk("1.3.6.1.2.1.1.1.0", timeout=1))

    args = captured["args"]
    # net-snmp >= 5.9.4 rechaza `-p` ("no longer used") y sale sin datos:
    # el puerto va en el argumento AGENT como HOST:PORT.
    assert "-p" not in args, args
    assert "172.16.126.2:1161" in args, args


def test_create_collectors_propagates_snmp_port(tmp_path):
    from src.collectors.main import create_collectors_from_config

    mgr = _manager(tmp_path)
    mgr.add_node(_olt_node(tmp_path))
    olts, _ = create_collectors_from_config(mgr, olt_timeout=15)

    assert len(olts) == 1
    assert olts[0].config.snmp_port == 1161


def test_onu_scan_propagates_snmp_port(tmp_path):
    from unittest.mock import patch
    from src.collectors import onu_scan
    from src.collectors.base import CollectorResult

    nodes_yaml = tmp_path / "nodes.yaml"
    nodes_yaml.write_text(
        "nodes:\n"
        "- name: P\n"
        "  mikrotiks: []\n"
        "  olts:\n"
        "  - ip: 172.16.126.2\n"
        "    hostname: OLT-PRUEBAS-1\n"
        "    community: public\n"
        "    snmp_port: 1161\n"
        "    modelo: V1600G1\n",
        encoding="utf-8",
    )
    seen = {}

    class _FakeCollector:
        def __init__(self, config=None):
            seen["config"] = config

        def capture_macs(self):
            return CollectorResult(
                success=True, metrics=[], errors=[], duration_seconds=0.0,
                device_name="OLT-PRUEBAS-1", device_ip="172.16.126.2",
            )

    with patch.object(onu_scan, "OltCollector", _FakeCollector):
        rc = onu_scan.main(
            ["--olt", "OLT-PRUEBAS-1", "--dry-run", "--nodes-path", str(nodes_yaml)]
        )

    assert rc == 0
    assert seen["config"].snmp_port == 1161


def test_snmp_live_uses_device_port(tmp_path):
    from unittest.mock import patch
    from src.api import snmp_live

    mgr = _manager(tmp_path)
    mgr.add_node(_olt_node(tmp_path))
    with patch("src.api.snmp_live.get_config_manager", return_value=mgr):
        creds = snmp_live.get_device_credentials("olt", "172.16.126.2")

    assert creds["snmp_port"] == 1161


def test_snmp_live_get_many_uses_configured_port():
    from unittest.mock import patch
    from src.api import snmp_live

    captured = {}

    async def _fake_create(addr, **kwargs):
        captured["addr"] = addr
        return object()

    with patch("pysnmp.hlapi.v3arch.asyncio.UdpTransportTarget.create", new=_fake_create):
        snmp_live._pysnmp_get_many(
            "172.16.126.2", "public", ["1.3.6.1.2.1.1.1.0"], snmp_port=1161
        )

    assert captured["addr"] == ("172.16.126.2", 1161)


def _triple_lookup_detector(tmp_path, lookup):
    from unittest.mock import MagicMock
    from src.fault_detector import FaultDetector, FaultDetectionConfig

    class _Cand:
        def __init__(self, olt, clients):
            self.olt = olt
            self.clients = clients

    class _Refresher:
        def __init__(self):
            self.seen = None

        def fetch(self, ip, community, snmp_port=161):
            self.seen = (ip, community, snmp_port)
            return {"1.1": 3}

        def onu_suffix(self, idx):
            return "1.1"

    refresher = _Refresher()
    det = FaultDetector(
        influx=MagicMock(), notifier=None,
        config=FaultDetectionConfig(state_file=str(tmp_path / "state.json")),
        olt_lookup=lookup, refresher=refresher,
    )
    cand = _Cand("OLT-1", [{"olt": "OLT-1", "onu_index": "1_1", "estado_onu": 1}])
    assert det._refresh_groups([cand], set()) is True
    return refresher.seen


def test_fault_detector_triple_lookup_passes_port(tmp_path):
    seen = _triple_lookup_detector(tmp_path, {"OLT-1": ("172.16.126.2", "public", 1161)})
    assert seen == ("172.16.126.2", "public", 1161)


def test_fault_detector_binary_lookup_falls_back_161(tmp_path):
    seen = _triple_lookup_detector(tmp_path, {"OLT-1": ("172.16.126.2", "public")})
    assert seen == ("172.16.126.2", "public", 161)


def test_fault_detector_fetch_uses_port():
    from unittest.mock import patch
    from src.fault_detector import OltStatusRefresher

    captured = {}

    def _fake_run(argv, **kwargs):
        captured["argv"] = argv
        return type("_R", (), {"returncode": 0})()

    with patch("src.fault_detector.shutil.which", return_value="snmpbulkwalk"), \
         patch("src.fault_detector.subprocess.run", side_effect=_fake_run):
        OltStatusRefresher().fetch("172.16.126.2", "public", snmp_port=1161)

    argv = captured["argv"]
    assert "-p" not in argv, argv
    assert "172.16.126.2:1161" in argv, argv


def test_snmp_agent_helper():
    from src.snmp_target import snmp_agent
    assert snmp_agent("172.16.126.2", 1161) == "172.16.126.2:1161"
    assert snmp_agent("172.16.74.10", 161) == "172.16.74.10"
    # sin puerto explícito conserva el comportamiento previo
    assert snmp_agent("172.16.74.10", None) == "172.16.74.10"
