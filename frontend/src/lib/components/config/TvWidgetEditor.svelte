<script lang="ts">
  import { onMount } from 'svelte';
  import type { DeviceRef, ReporteDiscovered, SeriesInfo } from '$lib/types';
  import type { TvSource, TvWidget, TvWidgetKind } from '$lib/types/tv-screens';
  import { catalogFor, normalizeBinding } from '$lib/config/tv-widgets';
  import type { TvCatalogEntry } from '$lib/config/tv-widgets';
  import { TV_CATALOG } from '$lib/config/tv-widgets';
  import { fetchReporteDiscover } from '$lib/api/reporte';

  /** Editor del enlace de un widget (spec §9 flujo 4): origen → equipo →
   *  interfaz/item → parámetros. Cada cambio emite el widget normalizado con
   *  `normalizeBinding`, que limpia el enlace y sincroniza la unidad del
   *  catálogo al cambiar de item. */

  export let widget: TvWidget;
  /** Columnas de la pantalla: acota el ancho editable del widget. */
  export let columns = 12;
  export let devices: DeviceRef[] = [];
  /** Series del snapshot; las dinámicas (source `series`) llegan en Fase 2. */
  export let series: SeriesInfo[] = [];
  /** Interfaces base (p. ej. `legacyTv.selected_interfaces`); para `interface`
   *  se amplían con `fetchReporteDiscover()` del equipo elegido. */
  export let interfaces: string[] = [];
  export let onChange: (next: TvWidget) => void = () => {};

  const KIND_LABELS: Partial<Record<TvWidgetKind, string>> = {
    kpi: 'KPI',
    series: 'Series',
    table: 'Tablas',
    'health-ring': 'Anillo de salud',
    sparkline: 'Sparkline',
    text: 'Texto'
  };

  const RANGE_OPTIONS = ['1h', '6h', '24h', '7d'];

  const SOURCE_LABELS: Partial<Record<TvSource, string>> = {
    summary: 'Resumen',
    device: 'Equipo',
    interface: 'Interfaz',
    series: 'Series',
    alerts: 'Alertas',
    table: 'Tabla',
    text: 'Texto'
  };

  let discovered: ReporteDiscovered = { mikrotiks: [], olts: [] };
  let columnsText = '';
  // La instancia se reutiliza al cambiar de widget: `columnas` se relee del
  // widget entrante; el descubrimiento se hace una sola vez. Tras un re-enlace
  // (normalizeBinding reinicia `params`) también se relee: el input no debe
  // mostrar las columnas del item anterior.
  let lastWidgetId: string | null = null;
  let lastBindingKey = '';

  onMount(() => {
    // Descubrimiento silencioso: si falla, el selector usa la lista base.
    fetchReporteDiscover()
      .then((hosts) => (discovered = hosts))
      .catch(() => {});
  });

  $: bindingKey = `${widget.binding.source}|${widget.binding.item}`;
  $: if (widget.id !== lastWidgetId || bindingKey !== lastBindingKey) {
    lastWidgetId = widget.id;
    lastBindingKey = bindingKey;
    columnsText = (widget.params.columns ?? []).join(', ');
  }

  // Solo se ofrecen kinds y sources con entradas reales en el catálogo:
  // `status` no tiene items todavía (Fase 2) y no debe aparecer.
  $: kindOptions = TV_CATALOG.reduce<TvWidgetKind[]>((order, entry) => {
    if (!order.includes(entry.kind)) order.push(entry.kind);
    return order;
  }, []);
  $: sourceOptions = [...new Set(catalogFor(widget.kind).map((entry) => entry.source))];
  // Los items se deduplican por clave: hay combos repetidos (p. ej. `cpuPct`
  // de MikroTik y de OLT) que comparten source/item y solo cambian de etiqueta.
  $: itemOptions = dedupeByItem(catalogFor(widget.kind).filter((entry) => entry.source === widget.binding.source));
  $: currentEntry = entryFor(widget);
  $: selectedDevice = devices.find((device) => device.id === widget.binding.deviceId) ?? null;
  $: interfaceOptions = selectedDevice
    ? dedupe([...discoveredInterfaces(selectedDevice), ...interfaces])
    : dedupe(interfaces);

  function dedupeByItem(entries: TvCatalogEntry[]): TvCatalogEntry[] {
    const seen = new Set<string>();
    return entries.filter((entry) => {
      if (seen.has(entry.item)) return false;
      seen.add(entry.item);
      return true;
    });
  }

  function dedupe(values: string[]): string[] {
    return [...new Set(values)];
  }

  /** Entrada vigente resuelta por la clave completa `kind|source|item`, sin
   *  reservas: un enlace heredado fuera del catálogo no se reasigna por sorpresa. */
  function entryFor(target: TvWidget): TvCatalogEntry | null {
    return (
      TV_CATALOG.find(
        (entry) =>
          entry.kind === target.kind &&
          entry.source === target.binding.source &&
          entry.item === target.binding.item
      ) ?? null
    );
  }

  function interfacesOf(hosts: Array<{ name: string; interfaces: string[] }>, name: string): string[] {
    return hosts.find((host) => host.name === name)?.interfaces ?? [];
  }

  /** Interfaces descubiertas del equipo: `ge_interfaces` en OLTs y el resto. */
  function discoveredInterfaces(device: DeviceRef): string[] {
    if (device.kind === 'olt') {
      return discovered.olts.find((host) => host.name === device.name)?.ge_interfaces ?? [];
    }
    return interfacesOf(discovered.mikrotiks, device.name);
  }

  function emit(next: TvWidget, entry: TvCatalogEntry | null): void {
    // Sin entrada exacta el cambio se emite tal cual: normalizarlo con una
    // entrada aproximada reasignaría el enlace sin que el usuario lo pida.
    onChange(entry ? normalizeBinding(next, entry) : next);
  }

  function setKind(kind: TvWidgetKind): void {
    const entry =
      catalogFor(kind).find((candidate) => candidate.source === widget.binding.source) ??
      catalogFor(kind)[0];
    emit({ ...widget, kind }, entry);
  }

  function setSource(source: string): void {
    const entry = catalogFor(widget.kind).find((candidate) => candidate.source === source);
    emit(widget, entry ?? null);
  }

  function setItem(item: string): void {
    const entry = catalogFor(widget.kind).find(
      (candidate) => candidate.source === widget.binding.source && candidate.item === item
    );
    emit(widget, entry ?? null);
  }

  function setDevice(deviceId: string): void {
    // Al cambiar de equipo la interfaz elegida ya no aplica: se descarta.
    const binding = { ...widget.binding, deviceId: deviceId || undefined, interfaceName: undefined };
    emit({ ...widget, binding }, entryFor({ ...widget, binding }));
  }

  function setInterface(interfaceName: string): void {
    const binding = { ...widget.binding, interfaceName: interfaceName || undefined };
    emit({ ...widget, binding }, entryFor({ ...widget, binding }));
  }

  function setTitle(title: string): void {
    emit({ ...widget, title }, entryFor(widget));
  }

  /** Tamaño del widget en la rejilla: ancho en columnas, alto en filas.
   *  `w` se acota a [1, columns] (un ancho mayor dejaría x negativo y el
   *  backend rechazaría el PUT) y `h` a [1, 24]. */
  function setLayoutSize(width: number, height: number): void {
    const w = Math.min(Math.max(Math.round(width) || widget.layout.w, 1), columns);
    const h = Math.min(Math.max(Math.round(height) || widget.layout.h, 1), 24);
    if (w === widget.layout.w && h === widget.layout.h) return;
    emit({ ...widget, layout: { ...widget.layout, w, h } }, entryFor(widget));
  }

  function patchParams(patch: Partial<TvWidget['params']>): void {
    const params: TvWidget['params'] = { ...widget.params, ...patch };
    for (const key of Object.keys(params) as Array<keyof TvWidget['params']>) {
      const value = params[key];
      if (value === undefined || value === '') delete params[key];
    }
    emit({ ...widget, params }, entryFor(widget));
  }

  /** `columnas` se edita como texto separado por comas. */
  function setColumnsText(value: string): void {
    columnsText = value;
    const columns = value
      .split(',')
      .map((column) => column.trim())
      .filter(Boolean);
    patchParams({ columns: columns.length ? columns : undefined });
  }

  function numeric(value: string): number | undefined {
    const trimmed = value.trim();
    if (!trimmed) return undefined;
    const parsed = Number(trimmed);
    return Number.isFinite(parsed) ? parsed : undefined;
  }
</script>

<div class="panel flex flex-col gap-3 p-4">
  <div class="flex items-center justify-between">
    <h3 class="text-sm font-semibold text-white">Editar widget</h3>
    <span class="text-[10px] uppercase tracking-wide text-surface-500">{currentEntry?.label ?? '—'}</span>
  </div>

  <div class="flex flex-col gap-1">
    <label class="label" for="tv-editor-title">Título</label>
    <input
      id="tv-editor-title"
      class="input"
      value={widget.title}
      on:input={(event) => setTitle(event.currentTarget.value)}
    />
  </div>

  <div class="grid grid-cols-2 gap-2">
    <div class="flex flex-col gap-1">
      <label class="label" for="tv-editor-width">Ancho (columnas)</label>
      <input
        id="tv-editor-width"
        class="input"
        type="number"
        min="1"
        max={columns}
        value={widget.layout.w}
        on:change={(event) => setLayoutSize(Number(event.currentTarget.value), widget.layout.h)}
      />
    </div>
    <div class="flex flex-col gap-1">
      <label class="label" for="tv-editor-height">Alto (filas)</label>
      <input
        id="tv-editor-height"
        class="input"
        type="number"
        min="1"
        max="24"
        value={widget.layout.h}
        on:change={(event) => setLayoutSize(widget.layout.w, Number(event.currentTarget.value))}
      />
    </div>
  </div>

  <div class="grid grid-cols-2 gap-2">
    <div class="flex flex-col gap-1">
      <label class="label" for="tv-editor-kind">Tipo</label>
      <select
        id="tv-editor-kind"
        class="input"
        value={widget.kind}
        on:change={(event) => setKind(event.currentTarget.value as TvWidgetKind)}
      >
        {#each kindOptions as kind (kind)}
          <option value={kind}>{KIND_LABELS[kind] ?? kind}</option>
        {/each}
      </select>
    </div>
    <div class="flex flex-col gap-1">
      <label class="label" for="tv-editor-source">Origen</label>
      <select
        id="tv-editor-source"
        class="input"
        value={widget.binding.source}
        on:change={(event) => setSource(event.currentTarget.value)}
      >
        {#each sourceOptions as source (source)}
          <option value={source}>{SOURCE_LABELS[source] ?? source}</option>
        {/each}
      </select>
    </div>
  </div>

  <div class="flex flex-col gap-1">
    <label class="label" for="tv-editor-item">Dato</label>
    <select
      id="tv-editor-item"
      class="input"
      value={widget.binding.item}
      on:change={(event) => setItem(event.currentTarget.value)}
    >
      {#each itemOptions as entry (entry.item)}
        <option value={entry.item}>{entry.label}</option>
      {/each}
    </select>
    {#if widget.kind === 'series' || widget.kind === 'sparkline'}
      <p class="text-[10px] text-surface-500">
        {series.length > 0
          ? `${series.length} series de tráfico disponibles en el snapshot.`
          : 'El histórico se consulta al renderizar; no depende de series precargadas.'}
      </p>
    {/if}
  </div>

  {#if widget.binding.source === 'device' || widget.binding.source === 'interface'}
    <div class="flex flex-col gap-1">
      <label class="label" for="tv-editor-device">Equipo</label>
      <select
        id="tv-editor-device"
        class="input"
        value={widget.binding.deviceId ?? ''}
        on:change={(event) => setDevice(event.currentTarget.value)}
      >
        <option value="">Selecciona equipo…</option>
        {#each devices as device (device.id)}
          <option value={device.id}>{device.name}</option>
        {/each}
      </select>
    </div>
  {/if}

  {#if widget.binding.source === 'interface'}
    <div class="flex flex-col gap-1">
      <label class="label" for="tv-editor-interface">Interfaz</label>
      <select
        id="tv-editor-interface"
        class="input"
        value={widget.binding.interfaceName ?? ''}
        on:change={(event) => setInterface(event.currentTarget.value)}
      >
        <option value="">Selecciona interfaz…</option>
        {#each interfaceOptions as name (name)}
          <option value={name}>{name}</option>
        {/each}
      </select>
      {#if interfaceOptions.length === 0}
        <p class="text-[10px] text-surface-500">Sin interfaces descubiertas para este equipo.</p>
      {/if}
    </div>
  {/if}

  <div class="grid grid-cols-2 gap-2">
    <div class="flex flex-col gap-1">
      <label class="label" for="tv-editor-unit">Unidad</label>
      <input
        id="tv-editor-unit"
        class="input"
        value={widget.params.unit ?? ''}
        on:input={(event) => patchParams({ unit: event.currentTarget.value || undefined })}
      />
    </div>
    <div class="flex flex-col gap-1">
      <label class="label" for="tv-editor-decimals">Decimales</label>
      <input
        id="tv-editor-decimals"
        class="input"
        type="number"
        min="0"
        value={widget.params.decimals ?? ''}
        on:input={(event) => patchParams({ decimals: numeric(event.currentTarget.value) })}
      />
    </div>
    <div class="flex flex-col gap-1">
      <label class="label" for="tv-editor-warn">Aviso</label>
      <input
        id="tv-editor-warn"
        class="input"
        type="number"
        value={widget.params.warn ?? ''}
        on:input={(event) => patchParams({ warn: numeric(event.currentTarget.value) })}
      />
    </div>
    <div class="flex flex-col gap-1">
      <label class="label" for="tv-editor-critical">Crítico</label>
      <input
        id="tv-editor-critical"
        class="input"
        type="number"
        value={widget.params.critical ?? ''}
        on:input={(event) => patchParams({ critical: numeric(event.currentTarget.value) })}
      />
    </div>
    <div class="flex flex-col gap-1">
      <label class="label" for="tv-editor-range">Rango</label>
      <select
        id="tv-editor-range"
        class="input"
        value={widget.params.range ?? ''}
        on:change={(event) => patchParams({ range: event.currentTarget.value || undefined })}
      >
        <option value="">—</option>
        {#each RANGE_OPTIONS as range (range)}
          <option value={range}>{range}</option>
        {/each}
      </select>
    </div>
    <div class="flex flex-col gap-1">
      <label class="label" for="tv-editor-columns">Columnas</label>
      <input
        id="tv-editor-columns"
        class="input"
        placeholder="separadas por comas"
        value={columnsText}
        on:input={(event) => setColumnsText(event.currentTarget.value)}
      />
    </div>
  </div>

  <div class="flex flex-col gap-1">
    <label class="label" for="tv-editor-text">Texto libre</label>
    <input
      id="tv-editor-text"
      class="input"
      value={widget.params.text ?? ''}
      on:input={(event) => patchParams({ text: event.currentTarget.value || undefined })}
    />
  </div>
</div>
