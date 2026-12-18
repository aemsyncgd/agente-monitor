<script lang="ts">
  import Card from '../ui/Card.svelte';
  import TimeSeriesChart from '../ui/TimeSeriesChart.svelte';
  import EmptyState from '../ui/EmptyState.svelte';
  import { snapshot } from '$lib/stores/snapshot';

  export let height = 260;

  $: series = $snapshot.series.filter((item) => item.unit === 'dBm' || item.id.includes('optical'));
</script>

<Card title="Potencia óptica" subtitle="Rx por ONU / PON · serie temporal">
  {#if series.length === 0}
    <EmptyState title="Sin serie óptica" detail="El backend aún no expone histórico de potencia óptica." />
  {:else}
    <TimeSeriesChart {series} {height} />
  {/if}
</Card>
