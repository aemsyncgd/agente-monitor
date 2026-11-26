<script lang="ts">
  import Card from '$lib/components/ui/Card.svelte';
  import TrendChart from '$lib/components/ui/TrendChart.svelte';
  import SummaryGrid from '$lib/components/dashboard/SummaryGrid.svelte';
  import AlertsPanel from '$lib/components/dashboard/AlertsPanel.svelte';
  import DeviceGrid from '$lib/components/dashboard/DeviceGrid.svelte';
  import EmptyState from '$lib/components/ui/EmptyState.svelte';
  import { snapshot } from '$lib/stores/snapshot';

  $: chartSeries = $snapshot.series.filter((series) => series.id === 'latency' || series.id === 'traffic');
</script>

<svelte:head><title>Resumen · Agente Monitor</title></svelte:head>

<div class="space-y-4">
  <SummaryGrid view="home" />

  <div class="grid gap-4 xl:grid-cols-[1.35fr_1fr]">
    <Card title="Tendencias de red" subtitle="Tráfico real de VIDANET-BACKBONE: WAN BESSER + vlan251_TECNOVEN">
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
