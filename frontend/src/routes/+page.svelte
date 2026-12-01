<script lang="ts">
  import Card from '$lib/components/ui/Card.svelte';
  import TrendChart from '$lib/components/ui/TrendChart.svelte';
  import SummaryGrid from '$lib/components/dashboard/SummaryGrid.svelte';
  import AlertsPanel from '$lib/components/dashboard/AlertsPanel.svelte';
  import DeviceGrid from '$lib/components/dashboard/DeviceGrid.svelte';
  import EmptyState from '$lib/components/ui/EmptyState.svelte';
  import { snapshot } from '$lib/stores/snapshot';
  import { chartColor } from '$lib/utils/series';
  import { formatBps, formatTrafficGbps } from '$lib/utils/format';

  const formatTrafficValue = (value: unknown): string =>
    formatTrafficGbps(typeof value === 'number' ? value : Number(value));

  $: trafficSeries = $snapshot.series.filter((series) => series.id.startsWith('traffic:'));
  $: chartSeries = trafficSeries.filter((series) => series.id.endsWith('-rx'));
  $: latencySeries = $snapshot.series.filter((series) => series.id === 'latency');
  $: latencyNow = latencySeries[0]?.points.at(-1)?.value;
  $: legendRows = chartSeries.map((rx, index) => {
    const tx = trafficSeries.find((series) => series.id === rx.id.replace(/-rx$/, '-tx'));
    const rxNow = rx.points.at(-1)?.value;
    const txNow = tx?.points.at(-1)?.value;
    return {
      label: rx.label,
      color: chartColor(index),
      rx: rxNow === undefined ? '—' : formatTrafficGbps(rxNow),
      tx: txNow === undefined ? '—' : formatTrafficGbps(txNow)
    };
  });
</script>

<svelte:head><title>Resumen · Agente Monitor</title></svelte:head>

<div class="space-y-4">
  <SummaryGrid view="home" />

  <div class="grid gap-4 xl:grid-cols-[1.35fr_1fr]">
    <Card title="Tendencias de red" subtitle="Tráfico por interfaz · Gbps · VIDANET-BACKBONE">
      <div slot="actions" class="flex shrink-0 items-center gap-2 pb-1">
        <div class="text-right leading-tight">
          <p class="text-[10px] uppercase tracking-wide text-surface-500">Latencia</p>
          <p class="text-sm font-semibold text-surface-200">
            {latencyNow === undefined ? '—' : `${latencyNow.toFixed(0)} ms`}
          </p>
        </div>
        {#if latencySeries.length}
          <div class="h-10 w-20"><TrendChart series={latencySeries} height={40} compact /></div>
        {/if}
      </div>
      {#if chartSeries.length}
        <TrendChart series={chartSeries} height={250} showLegend={false} valueFormat={formatTrafficValue} />
        <table class="mt-3 w-full text-left text-[11px]" aria-label="Tráfico por interfaz">
          <thead class="text-[10px] uppercase tracking-wide text-surface-500">
            <tr class="border-b border-white/10">
              <th class="px-2 py-1.5 font-medium">Interfaz</th>
              <th class="px-2 py-1.5 text-right font-medium">RX</th>
              <th class="px-2 py-1.5 text-right font-medium">TX</th>
            </tr>
          </thead>
          <tbody>
            {#each legendRows as row (row.label)}
              <tr class="border-b border-white/5">
                <td class="px-2 py-1.5 text-surface-300">
                  <span
                    class="mr-1.5 inline-block h-2 w-2 rounded-full align-middle"
                    style="background-color: {row.color}"
                  ></span>{row.label}
                </td>
                <td class="tabular px-2 py-1.5 text-right text-cyan-300">{row.rx}</td>
                <td class="tabular px-2 py-1.5 text-right text-fuchsia-300">{row.tx}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      {:else}
        <EmptyState title="Sin series" detail="El backend aún no entregó el histórico de esas interfaces." />
      {/if}
    </Card>
    <AlertsPanel view="home" limit={6} />
  </div>

  <DeviceGrid limit={12} />
</div>
