/** Estructura del menú: replica las secciones del index.html actual y añade TV/accesos. */
import { base } from '$app/paths';

/** `$page.url.pathname` incluye el BASE_PATH; las rutas internas no. */
export function localPath(pathname: string): string {
  if (base && (pathname === base || pathname.startsWith(`${base}/`))) {
    return pathname.slice(base.length) || '/';
  }
  return pathname;
}

export type IconName =
  | 'grid'
  | 'server'
  | 'router'
  | 'olt'
  | 'devices'
  | 'network'
  | 'clients'
  | 'logs'
  | 'settings'
  | 'shield'
  | 'tv';

export type NavBadge = 'alerts' | 'offline' | 'live';

export interface NavItem {
  id: string;
  label: string;
  href: string;
  icon: IconName;
  badge?: NavBadge;
}

export interface NavGroup {
  id: string;
  label: string;
  icon: IconName;
  /** Destino propio del grupo; el icono colapsado navega aquí. */
  href?: string;
  children: NavItem[];
}

export type NavEntry = NavItem | NavGroup;

export const navigation: NavEntry[] = [
  { id: 'dashboard', label: 'Resumen', href: '/', icon: 'grid' },
  {
    id: 'nodes',
    label: 'Nodos',
    icon: 'server',
    href: '/nodes',
    children: [
      { id: 'mikrotik', label: 'MikroTik', href: '/nodes/mikrotik', icon: 'router' },
      { id: 'olt', label: 'OLTs', href: '/nodes/olt', icon: 'olt' }
    ]
  },
  { id: 'devices', label: 'Dispositivos', href: '/devices', icon: 'devices', badge: 'offline' },
  { id: 'network', label: 'Red', href: '/network', icon: 'network' },
  { id: 'clients', label: 'Clientes | Servicios', href: '/clients', icon: 'clients' },
  { id: 'logs', label: 'Logs', href: '/logs', icon: 'logs', badge: 'alerts' },
  { id: 'config', label: 'Configuración', href: '/config', icon: 'settings' },
  { id: 'admin', label: 'Accesos', href: '/admin', icon: 'shield' },
  {
    id: 'tv',
    label: 'Pantallas TV',
    icon: 'tv',
    href: '/tv/backbone',
    children: [
      { id: 'tv-backbone', label: 'TV Backbone', href: '/tv/backbone', icon: 'tv' },
      { id: 'tv-olts', label: 'TV OLTs', href: '/tv/olts', icon: 'tv' }
    ]
  }
];

/** Antepone BASE_PATH a rutas internas usadas en goto()/href. */
export function withBase(path: string): string {
  if (!base || !path.startsWith('/')) return path;
  if (path === '/') return `${base}/`;
  return path.startsWith(`${base}/`) ? path : `${base}${path}`;
}

export function isGroup(entry: NavEntry): entry is NavGroup {
  return 'children' in entry;
}

export function pageTitle(rawPathname: string): string {
  const pathname = localPath(rawPathname);
  if (pathname === '/') return 'Resumen general';
  for (const entry of navigation) {
    if (isGroup(entry)) {
      for (const child of entry.children) if (pathname.startsWith(child.href)) return child.label;
    } else if (pathname.startsWith(entry.href) && entry.href !== '/') {
      return entry.label;
    }
  }
  if (pathname.startsWith('/backbone')) return 'Red';
  if (pathname.startsWith('/olts')) return 'OLTs';
  if (pathname.startsWith('/login') || pathname.startsWith('/auth')) return 'Acceso';
  return 'Dashboard';
}

export function sectionEyebrow(rawPathname: string): string {
  const pathname = localPath(rawPathname);
  if (pathname === '/') return 'Centro de operaciones';
  for (const entry of navigation) {
    if (isGroup(entry)) {
      if (entry.children.some((child) => pathname.startsWith(child.href))) return entry.label;
    } else if (pathname.startsWith(entry.href) && entry.href !== '/') {
      return 'Monitor';
    }
  }
  return 'Agente Monitor';
}
