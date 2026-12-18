<script lang="ts">
  import { onDestroy } from 'svelte';
  import TrendChart from '$lib/components/ui/TrendChart.svelte';
  import { fetchOpticalHistory } from '$lib/api/optical';
  import { OPTICAL_RANGE_KEYS, OPTICAL_RANGES } from '$lib/config/opticalRanges';
  import { hasOpticalTarget, opticalSeries, opticalSummaryStats } from '$lib/utils/optical';
  import type { SeriesInfo } from '$lib/types';
  import type { OpticalHistoryResponse } from '$lib/types/optical';

  export let oltName = '';
  export let onuSerial = '';
  export let compact = false;
  export let title = 'Potencia óptica';
  export let defaultRange = '1mes';

  let rangeKey = defaultRange;
  let data: OpticalHistoryResponse | null = null;
  let series: SeriesInfo[] = [];
  let loading = false;
  let error = '';
  let controller: AbortController | null = null;
  let lastKey = '';

  $: target = hasOpticalTarget(oltName, onuSerial);
  $: requestKey = `${oltName}|${onuSerial}|${rangeKey}`;
  $: if (!target) {
    controller?.abort();
    controller = null;
    data = null;
    series = [];
    error = '';
    loading = false;
  } else if (requestKey !== lastKey) {
    lastKey = requestKey;
    void load();
  }

  async function load(): Promise<void> {
    controller?.abort();
    const mine = new AbortController();
    controller = mine;
    loading = true;
    error = '';
    try {
      const result = await fetchOpticalHistory(oltName, onuSerial, rangeKey, mine.signal);
      if (mine.signal.aborted) return;
      data = result;
      series = opticalSeries(result.points);
    } catch {
      if (mine.signal.aborted) return;
      data = null;
      series = [];
      error = 'No se pudo cargar el histórico de potencia.';
    } finally {
      if (!mine.signal.aborted) loading = false;
    }
  }

  onDestroy(() => controller?.abort());
</script>

{#if target}
  <section>
    <header class="mb-2 flex flex-wrap items-center justify-between gap-2">
      <h4 class="text-xs font-semibold uppercase tracking-wide text-surface-500">{title}</h4>
      <div class="flex flex-wrap gap-1">
        {#each OPTICAL_RANGE_KEYS as key (key)}
          <button
            type="button"
            class="rounded border px-1.5 py-0.5 text-[10px] {key === rangeKey
              ? 'border-sky-400/40 bg-sky-400/10 text-sky-300'
              : 'border-white/10 text-surface-400 hover:bg-white/5'}"
            on:click={() => (rangeKey = key)}
          >{OPTICAL_RANGES[key].label}</button>
        {/each}
      </div>
    </header>

    {#if loading}
      <p class="py-4 text-center text-xs text-surface-500">Cargando histórico…</p>
    {:else if error}
      <p class="py-4 text-center text-xs text-amber-300">
        {error}
        <button type="button" class="ml-2 underline" on:click={load}>Reintentar</button>
      </p>
    {:else if !series.some((item) => item.points.length)}
      <div class="py-4 text-center text-xs text-surface-500 space-y-1">
        <p>No hay datos de potencia óptica en este rango.</p>
        <p class="text-[10px] text-surface-600">
          OLT: <span class="font-mono">{oltName}</span> · ONU: <span class="font-mono">{onuSerial}</span> · rango: {rangeKey}
        </p>
        <p class="text-[10px]">Si la ONU es reciente o el serial/OLT no coincide con InfluxDB, no habrá muestras. Prueba otro rango.</p>
      </div>
    {:else}
      <TrendChart
        {series}
        height={compact ? 190 : 250}
        {compact}
        yLabel="Potencia (dBm)"
        xLabel="Tiempo"
        emptyMessage="No hay datos de potencia óptica en este rango."
      />
      <p class="mt-1 text-[10px] text-surface-500">
        Eje Y: potencia (dBm). Eje X: tiempo. Pasa el mouse sobre la gráfica para ver Rx y Tx en ese punto.
      </p>
      <div class="mt-2 grid grid-cols-2 gap-2 text-center sm:grid-cols-4">
        {#each opticalSummaryStats(data?.summary ?? null) as stat}
          <div class="rounded-lg bg-surface-800 p-2">
            <p class="tabular text-xs font-semibold text-surface-200">{stat.value}</p>
            <p class="text-[10px] text-surface-500">{stat.label}</p>
          </div>
        {/each}
      </div>
    {/if}
  </section>
{/if}
