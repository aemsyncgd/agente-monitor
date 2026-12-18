<script lang="ts">
  /** Contenido de UN widget TV, renderizado por `kind` sobre el snapshot vivo.
   *  Es el mismo dibujo que ve la sala: `TvScreenView` lo usa en la rejilla de
   *  la TV y `TvCanvas` lo muestra dentro del lienzo del diseñador, de modo que
   *  configurar tipo/origen/tamaño se ve reflejado al instante (datos reales,
   *  o demo si el backend no responde). Campos ausentes se muestran como `—`. */
  import { dashboardConfig } from '$lib/stores/config';
  import { snapshot } from '$lib/stores/snapshot';
  import type { TvWidget } from '$lib/types/tv-screens';
  import { resolveRows, resolveSeries, resolveValue } from '$lib/config/tv-resolve';
  import { healthScore, toneOf, toneColor } from './tv-utils';
  import type { TableColumn } from '$lib/types/table';
  import TrendChart from '$lib/components/ui/TrendChart.svelte';
  import Sparkline from '$lib/components/ui/Sparkline.svelte';
  import TvKpi from './TvKpi.svelte';
  import TvHealthRing from './TvHealthRing.svelte';
  import TvTable from './TvTable.svelte';

  export let widget: TvWidget;
  /** Altura del widget en filas de rejilla: ajusta gráficas a su celda. */
  export let rowHeight = 56;

  function kpiTone(target: TvWidget, value: string | number | null) {
    if (typeof value !== 'number') return 'info' as const;
    const { warn, critical } = target.params;
    if (typeof critical === 'number' && value >= critical) return 'crit' as const;
    if (typeof warn === 'number' && value >= warn) return 'warn' as const;
    return 'ok' as const;
  }

  /** Columnas del widget `table`: etiquetas de la primera fila, recortadas a
   *  `params.columns` cuando el diseñador definió una selección. */
  function tableColumns(target: TvWidget, rows: Array<Record<string, string | number>>): TableColumn[] {
    const first = rows[0];
    if (!first) return [];
    const wanted = target.params.columns ?? [];
    const keys = wanted.length ? wanted.filter((key) => key in first) : Object.keys(first);
    return keys.map((key) => ({ key, label: key }));
  }

  function tableStatusKey(columns: TableColumn[]): string {
    if (columns.some((column) => column.key === 'Estado')) return 'Estado';
    if (columns.some((column) => column.key === 'Severidad')) return 'Severidad';
    return '';
  }

  function seriesValues(seriesId: string): number[] {
    const series = $snapshot.series.find((candidate) => candidate.id === seriesId);
    return series ? series.points.map((point) => point.value) : [];
  }
</script>

{#if widget.kind === 'kpi'}
  {@const resolved = resolveValue(widget.binding, $snapshot, $dashboardConfig)}
  <TvKpi
    label={widget.title}
    value={typeof resolved.value === 'number' && typeof widget.params.decimals === 'number'
      ? resolved.value.toFixed(widget.params.decimals)
      : resolved.value ?? '—'}
    unit={widget.params.unit ?? resolved.unit}
    tone={kpiTone(widget, resolved.value)}
  />
{:else if widget.kind === 'health-ring'}
  <TvHealthRing
    label={widget.title}
    value={healthScore($snapshot.summary)}
    tone={toneOf($snapshot.summary.health)}
    caption={$snapshot.summary.health.toUpperCase()}
  />
{:else if widget.kind === 'series'}
  {@const series = resolveSeries(widget.binding, $snapshot)}
  <div class="flex h-full flex-col rounded-2xl border border-white/[0.07] bg-[#0a1020]/80 px-3 py-2">
    <p class="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">{widget.title}</p>
    <div class="min-h-0 flex-1">
      {#if series.length}
        <TrendChart {series} height={widget.layout.h * rowHeight - 56} compact />
      {:else}
        <p class="flex h-full items-center justify-center text-sm text-surface-500">—</p>
      {/if}
    </div>
  </div>
{:else if widget.kind === 'sparkline'}
  {@const values = seriesValues(widget.binding.item)}
  <div class="flex h-full flex-col justify-center rounded-2xl border border-white/[0.07] bg-white/[0.025] px-4 py-2">
    <p class="truncate text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">{widget.title}</p>
    {#if values.length}
      <Sparkline {values} color={toneColor.info} height={widget.layout.h * rowHeight - 44} />
    {:else}
      <p class="text-sm text-surface-500">—</p>
    {/if}
  </div>
{:else if widget.kind === 'table'}
  {@const rows = resolveRows(widget.binding, $snapshot)}
  {@const columns = tableColumns(widget, rows)}
  <TvTable
    title={widget.title}
    {columns}
    {rows}
    statusKey={tableStatusKey(columns)}
    accent={widget.params.color ?? '#60a5fa'}
  />
{:else if widget.kind === 'text'}
  <div class="flex h-full flex-col justify-center rounded-2xl border border-white/[0.07] bg-white/[0.025] px-4 py-2">
    <p class="truncate text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">{widget.title}</p>
    <p class="mt-1 line-clamp-3 text-sm text-slate-200">{widget.params.text || '—'}</p>
  </div>
{:else}
  <div class="flex h-full flex-col justify-center rounded-2xl border border-white/[0.07] bg-white/[0.025] px-4 py-2">
    <p class="truncate text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">{widget.title}</p>
    <p class="text-sm text-surface-500">—</p>
  </div>
{/if}
