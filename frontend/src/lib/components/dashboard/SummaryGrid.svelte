<script lang="ts">
  import MetricCard from '../ui/MetricCard.svelte';
  import Sparkline from '../ui/Sparkline.svelte';
  import { isWidgetVisible } from '$lib/config/widgets';
  import { dashboardConfig } from '$lib/stores/config';
  import { snapshot } from '$lib/stores/snapshot';
  import type { ViewKey } from '$lib/types';

  export let view: ViewKey = 'home';

  $: summary = $snapshot.summary;
  $: visible = (key: string): boolean => isWidgetVisible($dashboardConfig, key, view);
  $: latencyPoints = $snapshot.series.find((series) => series.id === 'latency')?.points.map((point) => point.value) ?? [];
  $: trafficPoints = $snapshot.series.find((series) => series.id === 'traffic')?.points.map((point) => point.value) ?? [];

  function megabits(bps: number | undefined): string {
    if (!bps) return '—';
    return bps >= 1e9 ? `${(bps / 1e9).toFixed(2)} Gbps` : `${(bps / 1e6).toFixed(0)} Mbps`;
  }
</script>

<div class="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
  {#if visible('summary.health')}
    <MetricCard
      label="Estado general"
      value={summary.health.toUpperCase()}
      status={summary.health}
      tone={summary.health === 'ok' ? 'ok' : summary.health === 'warning' ? 'warn' : summary.health === 'critical' ? 'crit' : 'default'}
      hint={`${summary.totalDevices} equipos monitoreados`}
    />
  {/if}
  {#if visible('summary.devices')}
    <MetricCard
      label="Equipos en línea"
      value={`${summary.onlineDevices}/${summary.totalDevices}`}
      unit="up"
      tone={summary.offlineDevices ? 'warn' : 'ok'}
      hint={`${summary.offlineDevices} sin respuesta`}
    />
  {/if}
  {#if visible('summary.onus')}
    <MetricCard
      label="ONUs en línea"
      value={summary.onlineOnus.toLocaleString('es')}
      unit={`de ${summary.totalOnus}`}
      tone={summary.opticalAlerts ? 'warn' : 'ok'}
      hint={`${summary.opticalAlerts} con anomalía óptica`}
    />
  {/if}
  {#if visible('summary.latency')}
    <MetricCard label="Latencia media" value={summary.avgLatencyMs ?? '—'} unit="ms" hint="ICMP últimos minutos">
      <Sparkline values={latencyPoints.slice(-40)} color="#60a5fa" height={28} />
    </MetricCard>
  {/if}
  {#if visible('summary.traffic')}
    <MetricCard label="Tráfico backbone" value={megabits(summary.throughputBps)} hint="Rx agregado">
      <Sparkline values={trafficPoints.slice(-40)} color="#34d399" height={28} />
    </MetricCard>
  {/if}
  {#if visible('summary.alerts')}
    <MetricCard
      label="Alertas activas"
      value={summary.criticalAlerts + summary.warningAlerts}
      unit="eventos"
      tone={summary.criticalAlerts ? 'crit' : summary.warningAlerts ? 'warn' : 'ok'}
      hint={`${summary.criticalAlerts} críticas · ${summary.warningAlerts} avisos`}
    />
  {/if}
</div>
