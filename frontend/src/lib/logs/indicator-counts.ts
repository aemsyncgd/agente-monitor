import type { AlertInfo, ClientLogEvent, EquipmentLogEvent, LogSeverity } from '$lib/types';

export interface LogIndicatorCounts {
  critical: number;
  warning: number;
  info: number;
  total: number;
}

type LogLike = { severity: LogSeverity };

/**
 * Totales del menú Logs. Suman equipos, eventos de clientes por syslog y
 * anomalías ópticas. Es solo para los indicadores del menú: las tarjetas del
 * panel central siguen mostrando Equipos y Clientes por separado.
 */
export function countLogIndicators(state: {
  equipment: EquipmentLogEvent[];
  clientsSyslog: ClientLogEvent[];
  clientsOptical: AlertInfo[];
}): LogIndicatorCounts {
  const counts: LogIndicatorCounts = { critical: 0, warning: 0, info: 0, total: 0 };
  const all: LogLike[] = [...state.equipment, ...state.clientsSyslog, ...state.clientsOptical];
  for (const event of all) {
    if (event.severity === 'critical') counts.critical += 1;
    else if (event.severity === 'warning') counts.warning += 1;
    else counts.info += 1;
    counts.total += 1;
  }
  return counts;
}
