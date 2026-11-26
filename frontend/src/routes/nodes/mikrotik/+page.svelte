<script lang="ts">
  import SectionHeader from '$lib/components/layout/SectionHeader.svelte';
  import MikrotikPanel from '$lib/components/backbone/MikrotikPanel.svelte';
  import Card from '$lib/components/ui/Card.svelte';
  import TrendChart from '$lib/components/ui/TrendChart.svelte';
  import { snapshot } from '$lib/stores/snapshot';

  $: latency = $snapshot.series.filter((item) => item.id === 'latency');
  $: routers = $snapshot.mikrotiks;
</script>

<svelte:head><title>Nodos · MikroTik · Agente Monitor</title></svelte:head>

<SectionHeader
  description="Salud SNMP de los routers MikroTik: CPU, memoria, temperatura y latencia de control."
  stats={[
    { label: 'Routers', value: routers.length },
    { label: 'En línea', value: routers.filter((item) => item.status === 'ok').length, tone: 'ok' },
    { label: 'Sin respuesta', value: routers.filter((item) => item.status !== 'ok').length, tone: 'warn' }
  ]}
/>

<div class="grid gap-4 xl:grid-cols-[1.3fr_1fr]">
  <MikrotikPanel />
  <Card title="Latencia de control" subtitle="Serie ICMP agregada de los nodos">
    {#if latency.length}<TrendChart series={latency} height={230} />{:else}<p class="text-sm text-slate-500">Sin serie disponible.</p>{/if}
  </Card>
</div>
