<script lang="ts">
  import TvFrame from '$lib/components/layout/TvFrame.svelte';
  import TvHealthRing from '$lib/components/tv/TvHealthRing.svelte';
  import TvKpi from '$lib/components/tv/TvKpi.svelte';
  import TvTable from '$lib/components/tv/TvTable.svelte';
  import TrendChart from '$lib/components/ui/TrendChart.svelte';
  import { isWidgetVisible } from '$lib/config/widgets';
  import { dashboardConfig } from '$lib/stores/config';
  import { snapshot } from '$lib/stores/snapshot';
  import { healthScore, toneOf } from '$lib/components/tv/tv-utils';
  import type { TableColumn } from '$lib/types/table';

  const linkColumns: TableColumn[] = [
    { key: 'name', label: 'Enlace' },
    { key: 'route', label: 'Trayecto' },
    { key: 'status', label: 'Estado' },
    { key: 'latency', label: 'Latencia', align: 'right' },
    { key: 'loss', label: 'Pérdida', align: 'right' }
  ];
  const routerColumns: TableColumn[] = [
    { key: 'name', label: 'Router' },
    { key: 'status', label: 'Estado' },
    { key: 'cpu', label: 'CPU', align: 'right' },
    { key: 'memory', label: 'RAM', align: 'right' },
    { key: 'latency', label: 'ICMP', align: 'right' }
  ];

  $: visible = (key: string): boolean => isWidgetVisible($dashboardConfig, key, 'tv/backbone');
  $: summary = $snapshot.summary;
  $: score = healthScore(summary);
  $: tone = toneOf(summary.health);
  $: latencyTrend = $snapshot.series.find((item) => item.id === 'latency')?.points.slice(-24).map((point) => point.value) ?? [];
  $: trafficTrend = $snapshot.series.find((item) => item.id === 'traffic')?.points.slice(-24).map((point) => point.value) ?? [];
  $: signalSeries = $snapshot.series.filter((item) => item.id === 'latency' || item.id === 'traffic');
  $: linkRows = $snapshot.links.slice(0, 7).map((link) => ({
    id: link.id,
    name: link.name,
    route: `${link.from} → ${link.to}`,
    status: link.status,
    latency: `${link.latencyMs ?? 0} ms`,
    loss: `${link.lossPct ?? 0} %`
  }));
  $: routerRows = $snapshot.mikrotiks.slice(0, 7).map((router) => ({
    id: router.id,
    name: router.name,
    status: router.status,
    cpu: `${router.cpuPct ?? 0}%`,
    memory: `${router.memoryPct ?? 0}%`,
    latency: `${router.latencyMs ?? 0} ms`
  }));
</script>

<svelte:head><title>TV Backbone · Agente Monitor</title></svelte:head>

<TvFrame view="backbone" heading="Backbone en vivo" subheading="Monitoreo pasivo de enlaces y routers · sin acceso de escritura">
  <div class="grid h-full min-h-0 grid-cols-12 grid-rows-[auto_1fr] gap-4">
    <section class="col-span-3 flex flex-col justify-center rounded-2xl border border-white/[0.07] bg-white/[0.025] px-4 py-3">
      {#if visible('summary.health')}
        <TvHealthRing label={summary.health.toUpperCase()} value={score} {tone} caption="Índice de salud agregado" size={176} />
      {/if}
      <div class="mt-2 grid grid-cols-2 gap-3 border-t border-white/[0.07] pt-3 text-center">
        <div>
          <p class="tabular text-2xl font-semibold text-white">{summary.onlineDevices}<span class="text-sm text-slate-500">/{summary.totalDevices}</span></p>
          <p class="text-[10px] uppercase tracking-[0.14em] text-slate-500">Equipos up</p>
        </div>
        <div>
          <p class="tabular text-2xl font-semibold text-white">{$snapshot.links.filter((link) => link.status === 'ok').length}<span class="text-sm text-slate-500">/{$snapshot.links.length}</span></p>
          <p class="text-[10px] uppercase tracking-[0.14em] text-slate-500">Enlaces up</p>
        </div>
      </div>
    </section>

    <div class="col-span-6 grid grid-cols-2 content-start gap-4">
      {#if visible('summary.latency')}
        <TvKpi label="Latencia media" value={summary.avgLatencyMs ?? '—'} unit="ms" tone={(summary.avgLatencyMs ?? 0) > $dashboardConfig.thresholds.latencyWarnMs ? 'warn' : 'info'} hint="ICMP agregado" trend={latencyTrend} />
      {/if}
      {#if visible('summary.traffic')}
        <TvKpi label="Tráfico" value={summary.throughputBps ? (summary.throughputBps / 1e9).toFixed(2) : '—'} unit="Gbps" tone="ok" hint="Rx agregado" trend={trafficTrend} />
      {/if}
      {#if visible('summary.devices')}
        <TvKpi label="Disponibilidad" value={summary.totalDevices ? Math.round((summary.onlineDevices / summary.totalDevices) * 100) : 0} unit="%" tone={summary.offlineDevices ? 'warn' : 'ok'} progress={summary.totalDevices ? (summary.onlineDevices / summary.totalDevices) * 100 : 0} hint={`${summary.offlineDevices} equipos sin respuesta`} />
      {/if}
      {#if visible('summary.alerts')}
        <TvKpi label="Alertas activas" value={summary.criticalAlerts + summary.warningAlerts} tone={summary.criticalAlerts ? 'crit' : summary.warningAlerts ? 'warn' : 'ok'} hint={`${summary.criticalAlerts} críticas · ${summary.warningAlerts} avisos`} />
      {/if}
    </div>

    <section class="col-span-3 flex min-w-0 flex-col rounded-2xl border border-white/[0.07] bg-white/[0.025] px-4 py-3">
      <div class="flex items-center justify-between">
        <h2 class="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-300">Señal en vivo</h2>
        <span class="text-[10px] uppercase tracking-wider text-slate-500">LayerChart</span>
      </div>
      <div class="min-h-0 flex-1">
        <TrendChart series={signalSeries} height={112} compact />
      </div>
      <div class="mt-2 flex flex-wrap gap-3 text-[10px] text-slate-400">
        {#each signalSeries as item}
          <span class="flex items-center gap-1.5"><span class="h-1.5 w-1.5 rounded-full bg-sky-300"></span>{item.unit}</span>
        {/each}
      </div>
    </section>

    <div class="col-span-12 grid min-h-0 grid-cols-2 gap-4">
      <TvTable title="Enlaces del backbone" columns={linkColumns} rows={linkRows} statusKey="status" accent="#60a5fa" />
      <TvTable title="MikroTiks" columns={routerColumns} rows={routerRows} statusKey="status" accent="#34d399" />
    </div>
  </div>
</TvFrame>
