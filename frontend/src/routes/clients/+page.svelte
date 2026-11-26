<script lang="ts">
  import SectionHeader from '$lib/components/layout/SectionHeader.svelte';
  import OnuTable from '$lib/components/olts/OnuTable.svelte';
  import ClientSearch from '$lib/components/clients/ClientSearch.svelte';
  import { snapshot } from '$lib/stores/snapshot';

  $: onus = $snapshot.onus;
  $: customers = new Set(onus.map((onu) => onu.customer).filter(Boolean)).size;
</script>

<svelte:head><title>Clientes y servicios · Agente Monitor</title></svelte:head>

<SectionHeader
  description="Búsqueda múltiple de clientes con ficha completa y detalle de infraestructura, además del inventario de ONUs: serial, MAC, potencia Rx y distancia estimada."
  stats={[
    { label: 'Clientes', value: customers },
    { label: 'ONUs', value: onus.length },
    { label: 'Degradadas', value: onus.filter((onu) => onu.status !== 'online').length, tone: 'warn' }
  ]}
/>

<div class="space-y-4">
  <ClientSearch />
  <OnuTable />
</div>
