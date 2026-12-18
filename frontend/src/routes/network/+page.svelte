<script lang="ts">
  import SectionHeader from '$lib/components/layout/SectionHeader.svelte';
  import LinkTable from '$lib/components/backbone/LinkTable.svelte';
  import PingPanel from '$lib/components/backbone/PingPanel.svelte';
  import Card from '$lib/components/ui/Card.svelte';
  import TrendChart from '$lib/components/ui/TrendChart.svelte';
  import EmptyState from '$lib/components/ui/EmptyState.svelte';
  import { snapshot } from '$lib/stores/snapshot';
  import { chartColor } from '$lib/utils/series';
  import { formatTrafficGbps } from '$lib/utils/format';

  const formatTrafficValue = (value: unknown): string =>
    formatTrafficGbps(typeof value === 'number' ? value : Number(value));

  $: links = $snapshot.links;
  $: trafficSeries = $snapshot.series.filter((series) => series.id.startsWith('traffic:'));
  $: chartSeries = trafficSeries.filter((series) => series.id.endsWith('-rx'));
  $: legendRows = chartSeries.map((rx, index) => {
    const tx = trafficSeries.find((series) => series.id === rx.id.replace(/-rx$/, '-tx'));
    const rxNow = rx.points.at(-1)?.value;
    const txNow = tx?.points.at(-1)?.value;
    return {
      label: rx.label,
      color: chartColor(index),
      rx: rxNow === undefined ? '—' : formatTrafficGbps(rxNow),
      tx: txNow === undefined ? '—' : formatTrafficGbps(txNow)
    };
  });
</script>

<svelte:head><title>Red · Agente Monitor</title></svelte:head>

<SectionHeader
  description="Enlaces backbone, objetivos ICMP y tráfico agregado de interfaces seleccionadas."
  stats={[
    { label: 'Enlaces', value: links.length },
    { label: 'Objetivos ICMP', value: $snapshot.ping.length },
    { label: 'Latencia media', value: `${$snapshot.summary.avgLatencyMs ?? '—'} ms` }
  ]}
/>

<div class="space-y-4">
  <Card title="Tráfico backbone" subtitle="Interfaces seleccionadas · Rx/Tx · Gbps">
    {#if chartSeries.length}
      <TrendChart series={chartSeries} height={250} showLegend={false} valueFormat={formatTrafficValue} />
      <table class="mt-3 w-full text-left text-[11px]" aria-label="Tráfico por interfaz">
        <thead class="text-[10px] uppercase tracking-wide text-surface-500">
          <tr class="border-b border-white/10">
            <th class="px-2 py-1.5 font-medium">Interfaz</th>
            <th class="px-2 py-1.5 text-right font-medium">RX</th>
            <th class="px-2 py-1.5 text-right font-medium">TX</th>
          </tr>
        </thead>
        <tbody>
          {#each legendRows as row (row.label)}
            <tr class="border-b border-white/5">
              <td class="px-2 py-1.5 text-surface-300">
                <span
                  class="mr-1.5 inline-block h-2 w-2 rounded-full align-middle"
                  style="background-color: {row.color}"
                ></span>{row.label}
              </td>
              <td class="tabular px-2 py-1.5 text-right text-cyan-300">{row.rx}</td>
              <td class="tabular px-2 py-1.5 text-right text-fuchsia-300">{row.tx}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    {:else}
      <EmptyState title="Sin series" detail="No hay muestras de tráfico para las interfaces configuradas." />
    {/if}
  </Card>
  <LinkTable />
  <PingPanel />
</div>
