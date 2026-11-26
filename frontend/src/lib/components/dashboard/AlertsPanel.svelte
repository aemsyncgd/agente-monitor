<script lang="ts">
  import Card from '../ui/Card.svelte';
  import Badge from '../ui/Badge.svelte';
  import EmptyState from '../ui/EmptyState.svelte';
  import { isWidgetVisible } from '$lib/config/widgets';
  import { dashboardConfig } from '$lib/stores/config';
  import { snapshot } from '$lib/stores/snapshot';
  import type { AlertInfo, ViewKey } from '$lib/types';

  export let view: ViewKey = 'home';
  export let limit = 6;

  $: alerts = $snapshot.alerts.slice(0, limit);
  $: visible = isWidgetVisible($dashboardConfig, 'alerts.recent', view);

  function tone(severity: AlertInfo['severity']): 'crit' | 'warn' | 'info' {
    return severity === 'critical' ? 'crit' : severity === 'warning' ? 'warn' : 'info';
  }

  function ago(iso: string): string {
    const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60_000));
    if (minutes < 1) return 'ahora';
    if (minutes < 60) return `hace ${minutes} min`;
    return `hace ${Math.round(minutes / 60)} h`;
  }
</script>

{#if visible}
  <Card title="Alertas y anomalías recientes" subtitle={`${$snapshot.summary.criticalAlerts} críticas · ${$snapshot.summary.warningAlerts} avisos`}>
    {#if alerts.length === 0}
      <EmptyState title="Sin alertas" detail="No hay eventos recientes en la ventana consultada." />
    {:else}
      <ul class="divide-y divide-surface-800/80">
        {#each alerts as alert (alert.id)}
          <li class="flex gap-3 py-2.5 first:pt-0 last:pb-0">
            <div class="mt-0.5 shrink-0"><Badge tone={tone(alert.severity)} label={alert.severity} /></div>
            <div class="min-w-0">
              <p class="truncate text-sm font-medium text-surface-200">{alert.title}</p>
              {#if alert.detail}<p class="mt-0.5 truncate text-xs text-surface-500">{alert.detail}</p>{/if}
              <p class="mt-1 text-[11px] text-surface-600">{alert.source} · {ago(alert.timestamp)}</p>
            </div>
          </li>
        {/each}
      </ul>
    {/if}
  </Card>
{/if}
