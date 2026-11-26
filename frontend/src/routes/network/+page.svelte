<script lang="ts">
  import SectionHeader from '$lib/components/layout/SectionHeader.svelte';
  import LinkTable from '$lib/components/backbone/LinkTable.svelte';
  import PingPanel from '$lib/components/backbone/PingPanel.svelte';
  import Card from '$lib/components/ui/Card.svelte';
  import TrendChart from '$lib/components/ui/TrendChart.svelte';
  import { snapshot } from '$lib/stores/snapshot';

  $: links = $snapshot.links;
  $: series = $snapshot.series;
</script>

<svelte:head><title>Red · Agente Monitor</title></svelte:head>

<SectionHeader
  description="Enlaces backbone, objetivos ICMP y series temporales de latencia y tráfico agregado."
  stats={[
    { label: 'Enlaces', value: links.length },
    { label: 'Objetivos ICMP', value: $snapshot.ping.length },
    { label: 'Latencia media', value: `${$snapshot.summary.avgLatencyMs ?? '—'} ms` }
  ]}
/>

<div class="space-y-4">
  <Card title="Tráfico y latencia" subtitle="Tendencias compuestas (LayerChart)">
    {#if series.length}<TrendChart series={series} height={250} />{:else}<p class="text-sm text-slate-500">Sin series disponibles.</p>{/if}
  </Card>
  <LinkTable />
  <PingPanel />
</div>
