"""Etiquetas canónicas para el estado operacional de la ONU.

Los valores llegan ya resueltos desde `optical_power.status`, recolectado por
`OltCollector.OID_ONU_STATUS` (MIB VSolution V1600G, `gOnuStaInfoPhaseSta`).
El OID no se reproduce aquí: este módulo sólo formatea el código numérico
guardado por el colector.
"""

OLT_STATUS_LABELS: dict[int, str] = {
    0: "Logging",
    1: "LOS",
    2: "SyncMIB",
    3: "Online",
    4: "DyingGasp",
    5: "AuthFail",
    6: "Offline",
}


def format_olt_status(value: object) -> str:
    """Convierte el valor persistido por la OLT en etiqueta + código."""
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, float) and not value.is_integer():
        return ""
    try:
        code = int(value)
    except (TypeError, ValueError):
        return ""
    if code < 0:
        return ""
    label = OLT_STATUS_LABELS.get(code, "Desconocido")
    return f"{label} ({code})"
