<script lang="ts">
  import SectionHeader from '$lib/components/layout/SectionHeader.svelte';
  import Card from '$lib/components/ui/Card.svelte';
  import TrendChart from '$lib/components/ui/TrendChart.svelte';
  import MikrotikCardGrid from '$lib/components/nodes/MikrotikCardGrid.svelte';
  import MikrotikDetailModal from '$lib/components/nodes/MikrotikDetailModal.svelte';
  import { snapshot } from '$lib/stores/snapshot';
  import type { MikrotikInfo } from '$lib/types';

  $: latency = $snapshot.series.filter((item) => item.id === 'latency');
  $: routers = $snapshot.mikrotiks;
  let selected: MikrotikInfo | null = null;
</script>

<svelte:head><title>Nodos · MikroTik · Agente Monitor</title></svelte:head>

<SectionHeader
  description="Equipos MikroTik del inventario real. Pulsa una tarjeta para ver sus interfaces y tráfico."
  stats={[
    { label: 'Routers', value: routers.length },
    { label: 'En línea', value: routers.filter((item) => item.status === 'ok').length, tone: 'ok' },
    { label: 'Sin respuesta', value: routers.filter((item) => item.status !== 'ok').length, tone: 'warn' }
  ]}
/>

<div class="grid gap-4 xl:grid-cols-[1.3fr_1fr]">
  <MikrotikCardGrid devices={routers} on:select={(event) => (selected = event.detail)} />
  <Card title="Latencia de control" subtitle="Serie ICMP agregada de los nodos">
    {#if latency.length}<TrendChart series={latency} height={230} />{:else}<p class="text-sm text-slate-500">Sin serie disponible.</p>{/if}
  </Card>
</div>

{#if selected}
  <MikrotikDetailModal device={selected} on:close={() => (selected = null)} />
{/if}
