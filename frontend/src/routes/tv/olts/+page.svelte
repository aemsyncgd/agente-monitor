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

  const oltColumns: TableColumn[] = [
    { key: 'name', label: 'OLT' },
    { key: 'node', label: 'Nodo' },
    { key: 'status', label: 'Estado' },
    { key: 'onus', label: 'ONUs', align: 'right' },
    { key: 'cpu', label: 'CPU', align: 'right' }
  ];
  const alertColumns: TableColumn[] = [
    { key: 'severity', label: 'Nivel' },
    { key: 'title', label: 'Evento' },
    { key: 'source', label: 'Origen' },
    { key: 'time', label: 'Hora', align: 'right' }
  ];

  $: visible = (key: string): boolean => isWidgetVisible($dashboardConfig, key, 'tv/olts');
  $: summary = $snapshot.summary;
  $: score = healthScore(summary);
  $: tone = toneOf(summary.health);
  $: optical = $snapshot.series.find((item) => item.id === 'optical');
  $: opticalTrend = optical?.points.slice(-24).map((point) => point.value) ?? [];
  $: activeOlts = $snapshot.olts.filter((olt) => olt.status === 'ok').length;
  $: oltRows = $snapshot.olts.slice(0, 7).map((olt) => ({
    id: olt.id,
    name: olt.name,
    node: olt.node ?? '—',
    status: olt.status,
    onus: `${olt.onusOnline ?? 0}/${olt.onusTotal ?? 0}`,
    cpu: `${olt.cpuPct ?? 0}%`
  }));
  $: alertRows = $snapshot.alerts.slice(0, 6).map((alert) => ({
    id: alert.id,
    severity: alert.severity,
    title: alert.title,
    source: alert.source,
    time: new Date(alert.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  }));
  $: onuOnline = summary.onlineOnus;
  $: onuDegraded = Math.max(0, summary.totalOnus - summary.onlineOnus);
</script>

<svelte:head><title>TV OLTs · Agente Monitor</title></svelte:head>

<TvFrame view="olts" heading="Red óptica en vivo" subheading="OLTs, ONUs y potencia Rx · monitoreo pasivo, solo lectura">
  <div class="grid h-full min-h-0 grid-cols-12 grid-rows-[auto_1fr] gap-4">
    <section class="col-span-3 flex flex-col justify-center rounded-2xl border border-white/[0.07] bg-white/[0.025] px-4 py-3">
      {#if visible('summary.health')}
        <TvHealthRing label={summary.health.toUpperCase()} value={score} {tone} caption="Salud de la red óptica" size={176} />
      {/if}
      <div class="mt-2 space-y-2 border-t border-white/[0.07] pt-3">
        <div class="flex justify-between text-[11px]">
          <span class="text-slate-500">ONUs online</span><span class="tabular font-semibold text-emerald-300">{onuOnline.toLocaleString('es')}</span>
        </div>
        <div class="flex justify-between text-[11px]">
          <span class="text-slate-500">ONUs anómalas</span><span class="tabular font-semibold {onuDegraded ? 'text-amber-300' : 'text-slate-300'}">{onuDegraded}</span>
        </div>
        <div class="h-1.5 overflow-hidden rounded-full bg-white/[0.06]">
          <div class="h-full rounded-full bg-emerald-400 transition-[width] duration-700" style="width: {summary.totalOnus ? (onuOnline / summary.totalOnus) * 100 : 0}%"></div>
        </div>
      </div>
    </section>

    <div class="col-span-6 grid grid-cols-2 content-start gap-4">
      {#if visible('summary.onus')}
        <TvKpi label="ONUs en línea" value={summary.onlineOnus.toLocaleString('es')} unit={`/${summary.totalOnus}`} tone={summary.opticalAlerts ? 'warn' : 'ok'} hint="Clientes WISP conectados" />
      {/if}
      {#if visible('summary.alerts')}
        <TvKpi label="Anomalías ópticas" value={summary.opticalAlerts} tone={summary.opticalAlerts ? 'warn' : 'ok'} hint="Fuera de umbral Rx" />
      {/if}
      {#if visible('summary.devices')}
        <TvKpi label="OLTs activas" value={activeOlts} unit={`/${$snapshot.olts.length}`} tone="info" progress={$snapshot.olts.length ? (activeOlts / $snapshot.olts.length) * 100 : 0} hint="Equipos respondiendo" />
      {/if}
      {#if visible('summary.alerts')}
        <TvKpi label="Eventos activos" value={summary.criticalAlerts + summary.warningAlerts} tone={summary.criticalAlerts ? 'crit' : 'info'} hint={`${summary.criticalAlerts} críticos · ${summary.warningAlerts} avisos`} />
      {/if}
    </div>

    <section class="col-span-3 flex min-w-0 flex-col rounded-2xl border border-white/[0.07] bg-white/[0.025] px-4 py-3">
      <div class="flex items-center justify-between gap-2">
        <h2 class="truncate text-[11px] font-semibold uppercase tracking-[0.16em] text-slate-300">Potencia óptica Rx</h2>
        <span class="shrink-0 text-[10px] uppercase tracking-wider text-slate-500">dBm</span>
      </div>
      <div class="min-h-0 flex-1">
        {#if optical}
          <TrendChart series={[optical]} height={112} compact />
        {:else}
          <p class="py-10 text-center text-xs text-slate-500">Sin serie óptica</p>
        {/if}
      </div>
      <p class="mt-1 text-[10px] text-slate-500">
        Umbral aviso {$dashboardConfig.thresholds.opticalMinDbm} dBm · crítico {$dashboardConfig.thresholds.opticalCriticalDbm} dBm
      </p>
    </section>

    <div class="col-span-12 grid min-h-0 grid-cols-[1.15fr_1fr] gap-4">
      <TvTable title="OLTs" columns={oltColumns} rows={oltRows} statusKey="status" accent="#a78bfa" />
      <TvTable title="Últimos eventos" columns={alertColumns} rows={alertRows} statusKey="severity" accent="#fbbf24" />
    </div>
  </div>
</TvFrame>
