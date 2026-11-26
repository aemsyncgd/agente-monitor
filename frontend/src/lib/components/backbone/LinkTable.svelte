<script lang="ts">
  import Card from '../ui/Card.svelte';
  import DataTable from '../ui/DataTable.svelte';
  import { snapshot } from '$lib/stores/snapshot';
  import type { TableColumn } from '$lib/types/table';

  const columns: TableColumn[] = [
    { key: 'name', label: 'Enlace', width: '22%' },
    { key: 'from', label: 'Origen' },
    { key: 'to', label: 'Destino' },
    { key: 'status', label: 'Estado' },
    { key: 'latency', label: 'Latencia', align: 'right' },
    { key: 'loss', label: 'Pérdida', align: 'right' },
    { key: 'rx', label: 'Rx', align: 'right' },
    { key: 'tx', label: 'Tx', align: 'right' }
  ];

  function bps(value: number | undefined): string {
    if (!value) return '—';
    return value >= 1e9 ? `${(value / 1e9).toFixed(2)} Gbps` : `${(value / 1e6).toFixed(0)} Mbps`;
  }

  $: rows = $snapshot.links.map((link) => ({
    id: link.id,
    name: link.name,
    from: link.from,
    to: link.to,
    status: link.status,
    latency: link.latencyMs === undefined ? '—' : `${link.latencyMs.toFixed(1)} ms`,
    loss: link.lossPct === undefined ? '—' : `${link.lossPct.toFixed(2)} %`,
    rx: bps(link.rxBps),
    tx: bps(link.txBps)
  }));
</script>

<Card title="Enlaces backbone" subtitle="Latencia, pérdida y tráfico por enlace">
  <DataTable {columns} {rows} statusKey="status" pageSize={10} />
</Card>
