<script lang="ts">
  /** Gráfica de tendencias con LayerChart (Svelte 5). Datos del modelo canónico. */
  import { AreaChart, defaultChartPadding } from 'layerchart';
  import type { FormatType } from '@layerstack/utils';
  import type { SeriesInfo } from '$lib/types';
  import { buildSeriesRows } from '$lib/utils/series';

  export let series: SeriesInfo[] = [];
  export let height = 240;
  export let compact = false;
  export let showLegend = true;
  export let valueFormat: FormatType | undefined = undefined;

  $: rows = buildSeriesRows(series);
  $: data = rows.data;
  $: chartSeries = rows.chartSeries;
  $: tooltipProps = valueFormat
    ? { tooltip: { item: { format: valueFormat } } }
    : undefined;
</script>

{#if data.length}
  <div class="w-full overflow-hidden {compact ? '' : 'pt-2'}">
    <AreaChart
      {data}
      x="date"
      series={chartSeries}
      seriesLayout="overlap"
      padding={defaultChartPadding({ right: 12, top: 8, bottom: 16 })}
      {height}
      axis={!compact}
      grid={!compact}
      legend={!compact && showLegend}
      props={tooltipProps}
    />
  </div>
{:else}
  <div class="flex items-center justify-center text-xs text-surface-500" style="min-height: {height}px">
    Sin muestras suficientes
  </div>
{/if}
