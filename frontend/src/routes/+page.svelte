<script lang="ts">
  import Card from '$lib/components/ui/Card.svelte';
  import TrendChart from '$lib/components/ui/TrendChart.svelte';
  import SummaryGrid from '$lib/components/dashboard/SummaryGrid.svelte';
  import AlertsPanel from '$lib/components/dashboard/AlertsPanel.svelte';
  import DeviceGrid from '$lib/components/dashboard/DeviceGrid.svelte';
  import EmptyState from '$lib/components/ui/EmptyState.svelte';
  import { snapshot } from '$lib/stores/snapshot';

  $: chartSeries = $snapshot.series.filter(
    (series) => series.id === 'latency' || series.id.startsWith('traffic:')
  );
  $: latencySeries = $snapshot.series.filter((series) => series.id === 'latency');
  $: latencyNow = latencySeries[0]?.points.at(-1)?.value;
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
        <TrendChart series={chartSeries} height={250} />
      {:else}
        <EmptyState title="Sin series" detail="El backend aún no entregó el histórico de esas interfaces." />
      {/if}
    </Card>
    <AlertsPanel view="home" limit={6} />
  </div>

  <DeviceGrid limit={12} />
</div>
