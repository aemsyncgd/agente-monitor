<script lang="ts">
  /** Gráfica de tendencias con LayerChart (Svelte 5). Datos del modelo canónico. */
  import { AreaChart, defaultChartPadding } from 'layerchart';
  import type { SeriesInfo } from '$lib/types';
  import { seriesDate } from '$lib/utils/time';

  export let series: SeriesInfo[] = [];
  export let height = 240;
  export let compact = false;

  const palette = ['#60a5fa', '#34d399', '#fbbf24', '#a78bfa', '#f87171', '#22d3ee'];

  $: active = series.filter((item) => item.points.length > 1).slice(0, 4);
  $: count = Math.max(0, ...active.map((item) => item.points.length));
  $: data = Array.from({ length: count }, (_, index) => {
    const row: Record<string, Date | number> = {
      date: seriesDate(active[0]?.points[index]?.time ?? Date.now())
    };
    active.forEach((item, seriesIndex) => {
      row[`s${seriesIndex}`] = item.points[index]?.value ?? 0;
    });
    return row;
  });
  $: chartSeries = active.map((item, index) => ({
    key: `s${index}`,
    label: item.label,
    color: palette[index % palette.length]
  }));
</script>

{#if data.length}
  <div class="w-full overflow-hidden {compact ? '' : 'pt-2'}">
    <AreaChart
      {data}
      x="date"
      series={chartSeries}
      padding={defaultChartPadding({ right: 12, top: 8 })}
      {height}
      axis={!compact}
      grid={!compact}
      legend={!compact}
    />
  </div>
{:else}
  <div class="flex items-center justify-center text-xs text-surface-500" style="min-height: {height}px">
    Sin muestras suficientes
  </div>
{/if}
