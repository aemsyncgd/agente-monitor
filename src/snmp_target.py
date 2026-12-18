# src/snmp_target.py
"""Argumento AGENT para la CLI de net-snmp.

net-snmp >= 5.9.4 eliminó la opción `-p`: imprime
`Warning: -p option is no longer used - specify the remote host as HOST:PORT`
y sale mostrando el USAGE **sin devolver datos**. Como los collectors y el
fault detector lanzan `snmpget`/`snmpbulkwalk` por subproceso, usar `-p`
dejaba todas las caminatas SNMP en vacío.

El puerto se pasa por eso como parte del AGENT: `HOST:PORT`.
"""

from typing import Optional

DEFAULT_SNMP_PORT = 161


def snmp_agent(ip: str, port: Optional[int] = None) -> str:
    """`HOST:PORT` solo cuando el puerto difiere del estándar.

    Con 161 (o sin puerto) se devuelve la IP sola, igual que antes de soporte
    puertos personalizados, para no cambiar el comportamiento de los equipos
    existentes.
    """
    try:
        resolved = int(port) if port is not None else DEFAULT_SNMP_PORT
    except (TypeError, ValueError):
        resolved = DEFAULT_SNMP_PORT
    if resolved == DEFAULT_SNMP_PORT:
        return str(ip)
    return f"{ip}:{resolved}"
