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
  export let yLabel = '';
  export let xLabel = '';
  export let emptyMessage = 'Sin muestras en el rango seleccionado.';

  $: rows = buildSeriesRows(series);
  $: data = rows.data;
  $: chartSeries = rows.chartSeries;
  $: tooltipItem = valueFormat ? { format: valueFormat } : { format: 'decimal' as FormatType };
  $: props = {
    tooltip: { item: tooltipItem },
    xAxis: {
      format: (v: Date) =>
        v instanceof Date
          ? v.toLocaleString('es-BO', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
          : String(v),
      ...(xLabel ? { label: xLabel, labelPlacement: 'end' as const } : {})
    },
    yAxis: {
      ...(valueFormat ? { format: valueFormat } : {}),
      ...(yLabel ? { label: yLabel, labelPlacement: 'start' as const } : {})
    }
  };
</script>

{#if data.length}
  <div class="w-full overflow-hidden {compact ? 'pt-1' : 'pt-2'}">
    <AreaChart
      {data}
      x="date"
      series={chartSeries}
      seriesLayout="overlap"
      padding={defaultChartPadding({ left: compact ? 44 : 52, right: 12, top: 8, bottom: compact ? 24 : 28 })}
      {height}
      axis={true}
      grid={true}
      legend={showLegend}
      {props}
      tooltipContext={{ mode: 'band' }}
    />
  </div>
{:else}
  <div class="flex items-center justify-center text-xs text-surface-500" style="min-height: {height}px">
    {emptyMessage}
  </div>
{/if}
