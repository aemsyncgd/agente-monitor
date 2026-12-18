<script lang="ts">
  import SectionHeader from '$lib/components/layout/SectionHeader.svelte';
  import OltOverview from '$lib/components/olts/OltOverview.svelte';
  import OpticalChart from '$lib/components/olts/OpticalChart.svelte';
  import { snapshot } from '$lib/stores/snapshot';

  $: olts = $snapshot.olts;
  $: opticalAlerts = $snapshot.summary.opticalAlerts;
</script>

<svelte:head><title>Nodos · OLTs · Agente Monitor</title></svelte:head>

<SectionHeader
  description="Inventario de OLTs VSOL, puertos PON y potencia óptica de los clientes conectados."
  stats={[
    { label: 'OLTs', value: olts.length },
    { label: 'Activas', value: olts.filter((item) => item.status === 'ok').length, tone: 'ok' },
    { label: 'Anomalías Rx', value: opticalAlerts, tone: opticalAlerts ? 'warn' : 'ok' }
  ]}
/>

<div class="space-y-4">
  <OltOverview />
  <OpticalChart height={240} />
</div>
