<script lang="ts">
  import Card from '../ui/Card.svelte';
  import DataTable from '../ui/DataTable.svelte';
  import { snapshot } from '$lib/stores/snapshot';
  import type { TableColumn } from '$lib/types/table';

  const columns: TableColumn[] = [
    { key: 'name', label: 'Destino' },
    { key: 'ip', label: 'IP', mono: true },
    { key: 'type', label: 'Tipo' },
    { key: 'status', label: 'Estado' },
    { key: 'latency', label: 'Latencia', align: 'right' },
    { key: 'loss', label: 'Pérdida', align: 'right' }
  ];

  $: rows = $snapshot.ping.map((target) => ({
    id: target.id,
    name: target.name,
    ip: target.ip,
    type: target.type,
    status: target.status,
    latency: `${(target.latencyMs ?? 0).toFixed(1)} ms`,
    loss: `${(target.lossPct ?? 0).toFixed(2)} %`
  }));
  $: down = $snapshot.ping.filter((target) => target.status === 'critical').length;
</script>

<Card title="ICMP / DNS" subtitle={`${$snapshot.ping.length} objetivos · ${down} caídos`}>
  <DataTable {columns} {rows} statusKey="status" pageSize={10} emptyText="No hay objetivos de ping configurados." />
</Card>
