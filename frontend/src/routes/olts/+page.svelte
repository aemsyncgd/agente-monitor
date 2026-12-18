<script lang="ts">
  import SummaryGrid from '$lib/components/dashboard/SummaryGrid.svelte';
  import AlertsPanel from '$lib/components/dashboard/AlertsPanel.svelte';
  import OltOverview from '$lib/components/olts/OltOverview.svelte';
  import OpticalChart from '$lib/components/olts/OpticalChart.svelte';
  import OnuTable from '$lib/components/olts/OnuTable.svelte';
</script>

<svelte:head><title>OLTs y ONUs · Agente Monitor</title></svelte:head>

<div class="space-y-4">
  <SummaryGrid view="olts" />
  <OltOverview />

  <div class="grid gap-4 xl:grid-cols-[1.2fr_1fr]">
    <OpticalChart height={240} />
    <AlertsPanel view="olts" limit={6} />
  </div>

  <OnuTable />
</div>
