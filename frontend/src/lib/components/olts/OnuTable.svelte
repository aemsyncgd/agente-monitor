<script lang="ts">
  import Card from '../ui/Card.svelte';
  import DataTable from '../ui/DataTable.svelte';
  import { snapshot } from '$lib/stores/snapshot';
  import { dashboardConfig } from '$lib/stores/config';
  import type { TableColumn } from '$lib/types/table';

  export let compact = false;

  let oltFilter = '';
  let statusFilter = '';

  const columns: TableColumn[] = [
    { key: 'oltName', label: 'OLT' },
    { key: 'ponPort', label: 'PON' },
    { key: 'serial', label: 'Serial ONU', mono: true },
    { key: 'mac', label: 'MAC', mono: true },
    { key: 'customer', label: 'Cliente / WISP' },
    { key: 'rx', label: 'Rx (dBm)', align: 'right' },
    { key: 'distance', label: 'Dist.', align: 'right' },
    { key: 'status', label: 'Estado' }
  ];

  $: rxMin = $dashboardConfig.thresholds.opticalMinDbm;
  $: rxCritical = $dashboardConfig.thresholds.opticalCriticalDbm;
  $: rows = $snapshot.onus
    .filter((onu) => !oltFilter || onu.oltName === oltFilter)
    .filter((onu) => !statusFilter || onu.status === statusFilter)
    .map((onu) => ({
      id: onu.id,
      oltName: onu.oltName,
      ponPort: onu.ponPort,
      serial: onu.serial,
      mac: onu.mac ?? '—',
      customer: onu.customer ?? '—',
      rx: onu.rxPowerDbm === undefined ? '—' : `${onu.rxPowerDbm.toFixed(1)}${onu.rxPowerDbm <= rxCritical ? ' !' : onu.rxPowerDbm <= rxMin ? ' ⚠' : ''}`,
      distance: onu.distanceKm === undefined ? '—' : `${onu.distanceKm.toFixed(2)} km`,
      status: onu.status
    }));
  $: oltNames = Array.from(new Set($snapshot.onus.map((onu) => onu.oltName))).sort();
  $: degraded = $snapshot.onus.filter((onu) => onu.status !== 'online').length;
</script>

<Card title="ONUs / MACs por PON" subtitle={`${degraded} ONUs con estado anómalo · umbral ${rxMin} dBm`}>
  <div class="mb-3 flex flex-wrap gap-2">
    <select class="input max-w-[220px]" bind:value={oltFilter} aria-label="Filtrar por OLT">
      <option value="">Todas las OLTs</option>
      {#each oltNames as name}
        <option value={name}>{name}</option>
      {/each}
    </select>
    <select class="input max-w-[180px]" bind:value={statusFilter} aria-label="Filtrar por estado ONU">
      <option value="">Todos los estados</option>
      <option value="online">Online</option>
      <option value="degraded">Degradada</option>
      <option value="offline">Offline</option>
    </select>
  </div>
  <DataTable {columns} {rows} statusKey="status" pageSize={compact ? 12 : 15} />
</Card>
