/** Modelo canónico del dashboard. El adapter de API traduce los endpoints legacy. */

export type Role = 'admin' | 'operator' | 'viewer' | 'tv' | 'anonymous';
export type Health = 'ok' | 'warning' | 'critical' | 'unknown';
export type DataSource = 'real' | 'demo';
export type DeviceKind = 'olt' | 'mikrotik' | 'host';
export type ViewKey = 'home' | 'backbone' | 'olts' | 'tv/backbone' | 'tv/olts';
export type WidgetType = 'metric' | 'chart' | 'table' | 'status' | 'gauge';

export interface DeviceRef {
  id: string;
  kind: DeviceKind;
  name: string;
  ip?: string;
  node?: string;
  role?: string;
  model?: string;
  status: Health;
  discoveredAt: string;
  source: DataSource;
}

export interface MikrotikInfo extends DeviceRef {
  kind: 'mikrotik';
  cpuPct?: number;
  memoryPct?: number;
  tempC?: number;
  uptime?: string;
  latencyMs?: number;
  lossPct?: number;
  rxBps?: number;
  txBps?: number;
  firmware?: string;
  serial?: string;
  sysDescr?: string;
  pppoeOnline?: number;
  pppoeTotal?: number;
  uptimeHw?: number;
  uptimeNet?: number;
  freeMemoryBytes?: number;
  time?: string;
}

export interface OltInfo extends DeviceRef {
  kind: 'olt';
  ponPorts?: number;
  cpuPct?: number;
  memoryPct?: number;
  tempC?: number;
  onusOnline?: number;
  onusTotal?: number;
  opticalWarnings?: number;
  rxBps?: number;
  txBps?: number;
  modelo?: string;
  sysName?: string;
  uptime?: number;
  time?: string;
}

/** Tarjeta de nodo del inventario real (/api/nodes/). */
export interface NodeInfo {
  name: string;
  description: string;
  status: Health;
  intervalSeconds: number;
  mikrotikCount: number;
  oltCount: number;
  olts: Array<{ hostname: string; ip: string }>;
}

export interface LinkInfo {
  id: string;
  name: string;
  from: string;
  to: string;
  status: Health;
  latencyMs?: number;
  lossPct?: number;
  rxBps?: number;
  txBps?: number;
  updatedAt?: string;
}

export interface PingTarget {
  id: string;
  name: string;
  ip: string;
  type: string;
  enabled: boolean;
  status: Health;
  latencyMs?: number;
  lossPct?: number;
}

export interface OnuInfo {
  id: string;
  oltId: string;
  oltName: string;
  ponPort: string;
  serial: string;
  mac?: string;
  customer?: string;
  rxPowerDbm?: number;
  txPowerDbm?: number;
  distanceKm?: number;
  status: 'online' | 'offline' | 'degraded';
  lastSeen?: string;
}

export interface AlertInfo {
  id: string;
  severity: 'critical' | 'warning' | 'info';
  source: string;
  title: string;
  detail?: string;
  deviceId?: string;
  timestamp: string;
}

/** Evento funcional de un equipo (MikroTik, switch u OLT) proveniente de syslog. */
export type LogSeverity = 'critical' | 'warning' | 'info';

export type EquipmentLogGroup = 'mikrotik' | 'olt' | 'other';

export interface EquipmentLogEvent {
  id: string;
  severity: LogSeverity;
  device: string;
  deviceIp?: string;
  type: string;
  title: string;
  sample: string;
  count: number;
  firstSeen: string;
  lastSeen: string;
  group: EquipmentLogGroup;
}

export type ClientOnuEventType =
  | 'dying_gasp'
  | 'port_los'
  | 'offline'
  | 'online'
  | 'bip8'
  | 'register'
  | 'deregister';

/** Sesiones y credenciales PPPoE de abonados: también son eventos de cliente. */
export type ClientPppoeEventType =
  | 'auth_fail'
  | 'pppoe_conn'
  | 'pppoe_auth'
  | 'pppoe_close';

export type ClientLogEventType =
  | ClientOnuEventType
  | ClientPppoeEventType
  | 'login'
  | 'logout'
  | 'generic';

/** Sección de la página Logs a la que pertenece un evento de cliente. */
export type ClientLogCategory = 'ONU' | 'PPPoE';

export interface ClientLogEvent {
  id: string;
  severity: LogSeverity;
  device: string;
  deviceIp?: string;
  type: ClientLogEventType;
  category: ClientLogCategory;
  title: string;
  detail: string;
  count: number;
  lastSeen: string;
  group: EquipmentLogGroup;
}

/** Resultado combinado de la página Logs: equipos + clientes. */
export interface LogsPayload {
  equipment: EquipmentLogEvent[];
  clientsSyslog: ClientLogEvent[];
  clientsOptical: AlertInfo[];
  warnings: string[];
  windowMinutes: number;
  scanned: number;
  truncated: boolean;
}

export interface SeriesPoint {
  time: number;
  value: number;
}

export interface SeriesInfo {
  id: string;
  label: string;
  unit: string;
  points: SeriesPoint[];
}

export interface SummaryInfo {
  health: Health;
  generatedAt: string;
  totalDevices: number;
  onlineDevices: number;
  offlineDevices: number;
  totalOnus: number;
  onlineOnus: number;
  opticalAlerts: number;
  avgLatencyMs?: number;
  throughputBps?: number;
  criticalAlerts: number;
  warningAlerts: number;
}

export interface DashboardSnapshot {
  source: DataSource;
  fetchedAt: string;
  summary: SummaryInfo;
  devices: DeviceRef[];
  mikrotiks: MikrotikInfo[];
  olts: OltInfo[];
  links: LinkInfo[];
  ping: PingTarget[];
  onus: OnuInfo[];
  alerts: AlertInfo[];
  series: SeriesInfo[];
  /** Errores no fatales por endpoint; nunca se muestran trazas internas. */
  warnings: string[];
}

export interface Thresholds {
  opticalMinDbm: number;
  opticalCriticalDbm: number;
  latencyWarnMs: number;
  latencyCriticalMs: number;
  lossWarnPct: number;
}

export interface WidgetConfig {
  id: string;
  deviceId?: string;
  key: string;
  label: string;
  type: WidgetType;
  unit?: string;
  color: string;
  visible: boolean;
  views: ViewKey[];
  order: number;
  enabled: boolean;
  intervalSeconds?: number;
  thresholds?: Partial<Thresholds>;
  notifications?: { enabled: boolean; channel?: string };
}

export interface TvVisualConfig {
  refreshSeconds: number;
  theme: 'dark' | 'high-contrast';
  showClock: boolean;
  columns: number;
  fontScale: number;
  hideCursorMs: number;
}

/** Espejo exacto de `/api/tv/config`; se conserva para no perderlo al guardar. */
export interface LegacyTvConfig {
  wan1_interface: string;
  wan2_interface: string;
  wan2_sfp_physical: string;
  selected_interfaces: string[];
  refresh_seconds: number;
}

/** Configuración de escaneo de OLTs en tiempo real */
export interface ScanningField {
  key: keyof ScanningConfig;
  label: string;
  step: number | string;
  type: 'number' | 'range' | 'boolean';
  min?: number;
  max?: number;
}

export interface ScanningConfig {
  scanIntervalSeconds: number;      // Intervalo entre ciclos completos de escaneo
  walkDelaySeconds: number;         // Retraso entre walks SNMP consecutivos
  parallelOltScans: number;         // Número de OLTs a escanear en paralelo
  snmpTimeoutSeconds: number;       // Timeout por operación SNMP
  maxRetries: number;               // Máximo de reintentos SNMP
  g2bModeEnabled: boolean;          // Usar modo G2B para potencia óptica
  batchSizeG2B: number;             // Tamaño lote para walks G2B
}

/** Extensión al DashboardConfig con configuración de escaneo */
export interface DashboardConfigWithScanning {
  version: number;
  updatedAt: string;
  refreshSeconds: number;
  thresholds: Thresholds;
  notifications: { enabled: boolean; channel?: string };
  tv: TvVisualConfig;
  widgets: WidgetConfig[];
  devices: DeviceRef[];
  legacyTv?: LegacyTvConfig;
  scanning: ScanningConfig;
}

export interface DashboardConfig {
  version: number;
  updatedAt: string;
  refreshSeconds: number;
  thresholds: Thresholds;
  notifications: { enabled: boolean; channel?: string };
  tv: TvVisualConfig;
  widgets: WidgetConfig[];
  devices: DeviceRef[];
  legacyTv?: LegacyTvConfig;
  scanning: ScanningConfig;
  /** Qué tipos de log se muestran en el panel Logs, por grupo. */
  logFilters: LogFilters;
}

/** Reglas de visibilidad de tipos de log en el panel Logs. */
export interface LogFilters {
  /** Tipo de log de equipo (MikroTik / switch / OLT) → visible o no. */
  equipment: Record<string, boolean>;
  /** Tipo de evento de cliente (ONU / PPPoE / óptica) → visible o no. */
  clients: Record<string, boolean>;
}

/** Configuración del reporte diario enviado por Telegram (endpoint /api/reporte). */
export interface ReporteInterfaceConfig {
  name: string;
  /** true = se incluye en el gráfico histórico de la ventana no-monitoreo. */
  analyze: boolean;
}

export interface ReporteMikrotikConfig {
  name: string;
  interfaces: ReporteInterfaceConfig[];
}

export interface ReporteOltConfig {
  name: string;
  ge_interfaces: ReporteInterfaceConfig[];
  pon_monitoring: boolean;
}

export interface ReporteConfig {
  enabled: boolean;
  schedules: string[];
  mikrotiks: ReporteMikrotikConfig[];
  olts: ReporteOltConfig[];
}

export interface ReporteStatus {
  enabled: boolean;
  status: 'active' | 'paused';
  mikrotiks_configured: number;
  olts_configured: number;
  schedules: string[];
  analyzed_interfaces: number;
}

export interface ReporteDiscovered {
  mikrotiks: Array<{ name: string; interfaces: string[] }>;
  olts: Array<{ name: string; ge_interfaces: string[] }>;
  error?: string;
}

export interface AccessEntry {
  email: string;
  name?: string;
  role: Exclude<Role, 'tv' | 'anonymous'>;
  enabled: boolean;
  createdAt: string;
  lastLogin?: string;
}

export interface TvTokenInfo {
  id: string;
  label: string;
  tokenPrefix: string;
  /** `all`, un alias legacy (`backbone`/`olts`) o el id de una pantalla diseñada. */
  view: string;
  expiresAt?: string;
  revoked: boolean;
}

export interface SessionInfo {
  authenticated: boolean;
  role: Role;
  email?: string;
  name?: string;
  provider?: 'google' | 'auth0' | 'oidc' | 'demo' | 'apikey' | 'none';
  token?: string;
  expiresAt?: number;
  source: 'oidc' | 'apikey' | 'demo' | 'anonymous' | 'local';
}

export interface ApiResult<T> {
  data: T;
  source: DataSource;
}

/** Inventario crudo del menú Dispositivos (campos que el snapshot canónico no conserva). */
export type ManagedKind = 'mikrotik' | 'olt';

export interface ManagedDevice {
  kind: ManagedKind;
  ip: string;
  hostname: string;
  node: string;
  community?: string;
  snmp_port?: number;
  role?: string;
  modelo?: string;
  conectado_a?: string;
  pon_count?: number;
  descripcion?: string;
  status?: string;
  pingOk?: boolean;
}

export interface ManagedInventory {
  mikrotiks: ManagedDevice[];
  olts: ManagedDevice[];
  pingOkByIp: Record<string, boolean>;
}

export type TopologyNodeStatus = 'online' | 'ping' | 'down' | 'core' | 'external';
export type TopologyNodeType = 'core' | 'external' | 'mikrotik' | 'olt';

export interface TopologyNode {
  id: string;
  label: string;
  ip: string;
  node: string;
  type: TopologyNodeType;
  status: TopologyNodeStatus;
  device: ManagedDevice | null;
}

export interface TopologyEdge {
  from: string;
  to: string;
  virtual: boolean;
}

export interface Topology {
  nodes: TopologyNode[];
  edges: TopologyEdge[];
  nodesMap: Record<string, TopologyNode>;
}

export interface MapSelection {
  node: TopologyNode;
  path: Array<{ id: string; label: string; type: TopologyNodeType }>;
  affected: TopologyNode[];
  impactText: string;
  metrics: Record<string, string> | null;
  showAffected: boolean;
}

export interface DeviceTestResult {
  success: boolean;
  logs: string[];
  details?: Record<string, unknown>;
}

export interface MikrotikFormValues {
  node: string;
  ip: string;
  hostname: string;
  community: string;
  snmp_port: number;
  role: string;
  modelo: string;
  conectado_a: string;
}

export interface OltFormValues {
  node: string;
  ip: string;
  hostname: string;
  community: string;
  snmp_port: number;
  modelo: string;
  pon_count: number;
  descripcion: string;
  conectado_a: string;
}

export interface NodeFormValues {
  name: string;
  description: string;
  interval_seconds: number;
}
