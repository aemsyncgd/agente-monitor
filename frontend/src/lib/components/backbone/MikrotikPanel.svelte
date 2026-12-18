<script lang="ts">
  import Card from '../ui/Card.svelte';
  import StatusPill from '../ui/StatusPill.svelte';
  import Sparkline from '../ui/Sparkline.svelte';
  import EmptyState from '../ui/EmptyState.svelte';
  import { snapshot } from '$lib/stores/snapshot';
  import { dashboardConfig } from '$lib/stores/config';

  $: routers = $snapshot.mikrotiks;
  $: latencyPoints = $snapshot.series.find((series) => series.id === 'latency')?.points.map((point) => point.value) ?? [];
  $: warnMs = $dashboardConfig.thresholds.latencyWarnMs;

  function barClass(value: number | undefined): string {
    const current = value ?? 0;
    return current >= 85 ? 'bg-crit' : current >= 65 ? 'bg-warn' : 'bg-info';
  }
</script>

<Card title="MikroTiks" subtitle="CPU, memoria, temperatura y salud SNMP">
  {#if routers.length === 0}
    <EmptyState title="Sin MikroTiks" detail="No hay dispositivos reportados por el inventario." />
  {:else}
    <div class="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
      {#each routers as router (router.id)}
        <div class="rounded-lg border border-surface-700/70 bg-surface-850/60 p-3">
          <div class="flex items-start justify-between gap-2">
            <div class="min-w-0">
              <p class="truncate text-sm font-semibold text-surface-100">{router.name}</p>
              <p class="truncate font-mono text-[11px] text-surface-500">{router.ip ?? '—'} · {router.role ?? 'router'}</p>
            </div>
            <StatusPill status={router.status} />
          </div>

          <div class="mt-3 grid grid-cols-3 gap-2 text-center">
            <div class="rounded bg-surface-800/70 py-1.5">
              <p class="label">CPU</p>
              <p class="tabular text-sm font-semibold text-surface-100">{router.cpuPct ?? 0}%</p>
            </div>
            <div class="rounded bg-surface-800/70 py-1.5">
              <p class="label">MEM</p>
              <p class="tabular text-sm font-semibold text-surface-100">{router.memoryPct ?? 0}%</p>
            </div>
            <div class="rounded bg-surface-800/70 py-1.5">
              <p class="label">TEMP</p>
              <p class="tabular text-sm font-semibold text-surface-100">{router.tempC ?? 0}°C</p>
            </div>
          </div>

          <div class="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-700">
            <div class="h-full {barClass(router.cpuPct)}" style="width: {Math.min(100, router.cpuPct ?? 0)}%"></div>
          </div>

          <div class="mt-2 flex items-center justify-between text-xs">
            <span class="text-surface-400" class:text-warn={(router.latencyMs ?? 0) > warnMs}>
              ICMP {router.latencyMs ?? 0} ms · pérdida {router.lossPct ?? 0}%
            </span>
            <Sparkline values={latencyPoints.slice(-24)} color="#60a5fa" height={22} />
          </div>
        </div>
      {/each}
    </div>
  {/if}
</Card>
