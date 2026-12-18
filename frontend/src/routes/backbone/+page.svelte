<script lang="ts">
  import Card from '$lib/components/ui/Card.svelte';
  import TrendChart from '$lib/components/ui/TrendChart.svelte';
  import SummaryGrid from '$lib/components/dashboard/SummaryGrid.svelte';
  import LinkTable from '$lib/components/backbone/LinkTable.svelte';
  import MikrotikPanel from '$lib/components/backbone/MikrotikPanel.svelte';
  import PingPanel from '$lib/components/backbone/PingPanel.svelte';
  import { snapshot } from '$lib/stores/snapshot';

  $: latency = $snapshot.series.filter((series) => series.id === 'latency');
</script>

<svelte:head><title>Backbone · Agente Monitor</title></svelte:head>

<div class="space-y-4">
  <SummaryGrid view="backbone" />

  <div class="grid gap-4 xl:grid-cols-[1fr_1.3fr]">
    <Card title="Latencia backbone" subtitle="Serie temporal ICMP (LayerChart)">
      {#if latency.length}<TrendChart series={latency} height={230} />{:else}<p class="text-sm text-surface-500">Sin serie disponible.</p>{/if}
    </Card>
    <MikrotikPanel />
  </div>

  <LinkTable />
  <PingPanel />
</div>
