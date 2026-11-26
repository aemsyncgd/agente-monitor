import type { DashboardConfig, ViewKey, WidgetConfig } from '$lib/types';

export function widgetFor(config: DashboardConfig, key: string, view: ViewKey): WidgetConfig | undefined {
  return config.widgets.find((widget) => widget.key === key && widget.views.includes(view));
}

export function isWidgetVisible(config: DashboardConfig, key: string, view: ViewKey): boolean {
  const widget = widgetFor(config, key, view);
  return Boolean(widget && widget.visible && widget.enabled);
}

export function widgetsForView(config: DashboardConfig, view: ViewKey): WidgetConfig[] {
  return config.widgets
    .filter((widget) => widget.views.includes(view) && widget.visible && widget.enabled)
    .sort((a, b) => a.order - b.order);
}

export function viewFromPath(pathname: string): ViewKey {
  if (pathname.includes('/tv/backbone')) return 'tv/backbone';
  if (pathname.includes('/tv/olts')) return 'tv/olts';
  if (pathname.startsWith('/backbone')) return 'backbone';
  if (pathname.startsWith('/olts')) return 'olts';
  return 'home';
}
