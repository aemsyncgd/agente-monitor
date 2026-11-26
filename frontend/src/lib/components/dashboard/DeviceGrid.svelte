<script lang="ts">
  import Card from '../ui/Card.svelte';
  import StatusPill from '../ui/StatusPill.svelte';
  import EmptyState from '../ui/EmptyState.svelte';
  import { snapshot } from '$lib/stores/snapshot';
  import type { DeviceRef } from '$lib/types';

  export let limit = 12;

  let filter: 'all' | 'olt' | 'mikrotik' = 'all';

  function setFilter(value: string): void {
    filter = value === 'olt' || value === 'mikrotik' ? value : 'all';
  }

  $: devices = $snapshot.devices
    .filter((device) => filter === 'all' || device.kind === filter)
    .slice(0, limit);

  function detail(device: DeviceRef): string {
    if (device.kind === 'olt') {
      const olt = $snapshot.olts.find((item) => item.id === device.id);
      return olt ? `${olt.onusOnline ?? 0}/${olt.onusTotal ?? 0} ONUs · ${olt.ponPorts ?? 0} PON` : device.ip ?? '';
    }
    const mk = $snapshot.mikrotiks.find((item) => item.id === device.id);
    return mk ? `CPU ${mk.cpuPct ?? 0}% · ${mk.latencyMs ?? 0} ms` : device.ip ?? '';
  }
</script>

<Card title="Grilla de equipos" subtitle="Inventario vivo de Redis / InfluxDB">
  <div slot="actions" class="flex gap-1 rounded-lg border border-surface-700 bg-surface-850 p-0.5 text-xs">
    {#each [['all', 'Todos'], ['mikrotik', 'MikroTik'], ['olt', 'OLTs']] as [value, label]}
      <button
        type="button"
        class="rounded-md px-2 py-1 transition {filter === value ? 'bg-surface-700 text-white' : 'text-surface-400 hover:text-surface-200'}"
        on:click={() => setFilter(value)}
      >
        {label}
      </button>
    {/each}
  </div>

  {#if devices.length === 0}
    <EmptyState title="Sin equipos" detail="El inventario del backend está vacío o aún no se ha consultado." />
  {:else}
    <div class="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
      {#each devices as device (device.id)}
        <div class="rounded-lg border border-surface-700/70 bg-surface-850/60 p-3">
          <div class="flex items-start justify-between gap-2">
            <div class="min-w-0">
              <p class="truncate text-sm font-medium text-surface-100">{device.name}</p>
              <p class="truncate font-mono text-[11px] text-surface-500">{device.ip ?? '—'} · {device.node ?? 'sin nodo'}</p>
            </div>
            <StatusPill status={device.status} />
          </div>
          <div class="mt-2 flex items-center justify-between gap-2 text-xs text-surface-400">
            <span class="truncate">{detail(device)}</span>
            <span class="shrink-0 rounded bg-surface-700/70 px-1.5 py-0.5 text-[10px] uppercase text-surface-300">{device.kind}</span>
          </div>
        </div>
      {/each}
    </div>
  {/if}
</Card>
