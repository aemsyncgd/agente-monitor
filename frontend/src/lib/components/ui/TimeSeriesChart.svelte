<script lang="ts">
  import { onMount } from 'svelte';
  import uPlot from 'uplot';
  import 'uplot/dist/uPlot.min.css';
  import type { SeriesInfo } from '$lib/types';
  import { seriesDate } from '$lib/utils/time';

  export let series: SeriesInfo[] = [];
  export let height = 220;
  export let compact = false;

  let host: HTMLDivElement;
  let chart: uPlot | null = null;
  let observer: ResizeObserver | null = null;
  let signature = '';

  const palette = ['#60a5fa', '#34d399', '#fbbf24', '#a78bfa', '#f87171', '#22d3ee', '#fb923c', '#94a3b8'];

  function compactNumber(value: number): string {
    const abs = Math.abs(value);
    if (abs >= 1e9) return `${(value / 1e9).toFixed(1)}G`;
    if (abs >= 1e6) return `${(value / 1e6).toFixed(1)}M`;
    if (abs >= 1e3) return `${(value / 1e3).toFixed(1)}k`;
    return value.toFixed(abs < 10 ? 1 : 0);
  }

  function alignedData(): uPlot.AlignedData {
    const x = series[0]?.points.map((point) => point.time) ?? [];
    const ys = series.map((item) => item.points.map((point) => point.value));
    return [x, ...ys] as uPlot.AlignedData;
  }

  function buildOptions(): uPlot.Options {
    return {
      width: Math.max(240, host?.clientWidth ?? 600),
      height,
      padding: [12, 12, 0, 0],
      scales: { x: { time: true }, y: { auto: true } },
      axes: [
        {
          stroke: '#8296b0',
          grid: { stroke: '#1e2d45', width: 1 },
          ticks: { stroke: '#2b3d57', width: 1 },
          values: (_u, splits) =>
            splits.map((value) =>
              seriesDate(value).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
            )
        },
        {
          stroke: '#8296b0',
          grid: { stroke: '#1e2d45', width: 1 },
          ticks: { stroke: '#2b3d57', width: 1 },
          values: (_u, splits) => splits.map(compactNumber),
          size: 52
        }
      ],
      series: [
        { label: 'tiempo' },
        ...series.map((item, index) => ({
          label: item.label,
          stroke: palette[index % palette.length],
          width: 2,
          points: { show: false },
          fill: undefined
        }))
      ],
      legend: { show: !compact, live: false },
      cursor: { drag: { x: false, y: false }, points: { show: false } },
      hooks: {}
    };
  }

  function rebuild(): void {
    if (!host) return;
    chart?.destroy();
    chart = new uPlot(buildOptions(), alignedData(), host);
    signature = `${series.map((item) => item.id).join('|')}:${height}:${compact}`;
  }

  function update(): void {
    if (!host) return;
    const next = `${series.map((item) => item.id).join('|')}:${height}:${compact}`;
    if (next !== signature || !chart) {
      rebuild();
      return;
    }
    chart.setData(alignedData());
  }

  onMount(() => {
    update();
    if (typeof ResizeObserver !== 'undefined') {
      observer = new ResizeObserver(() => {
        if (chart && host) chart.setSize({ width: Math.max(240, host.clientWidth), height });
      });
      observer.observe(host);
    }
    return () => {
      observer?.disconnect();
      chart?.destroy();
      chart = null;
    };
  });

  $: chartTick = [series, height, compact];
  $: if (host && chartTick) update();
</script>

<div bind:this={host} class="w-full overflow-hidden" style="min-height: {height}px" aria-label="Gráfico de series temporales"></div>
