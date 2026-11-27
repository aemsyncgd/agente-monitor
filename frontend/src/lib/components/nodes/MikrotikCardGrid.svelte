<script lang="ts">
  import { createEventDispatcher } from 'svelte';
  import type { MikrotikInfo } from '$lib/types';
  import Card from '$lib/components/ui/Card.svelte';
  import StatusPill from '$lib/components/ui/StatusPill.svelte';
  import { formatBps } from '$lib/utils/format';

  export let devices: MikrotikInfo[] = [];

  const dispatch = createEventDispatcher<{ select: MikrotikInfo }>();
</script>

<div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
  {#each devices as device (device.id)}
    <button
      type="button"
      class="w-full text-left transition hover:-translate-y-0.5 focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-400"
      aria-label="Ver detalle de {device.name}"
      on:click={() => dispatch('select', device)}
    >
      <Card title={device.name} padded={false}>
        <div slot="actions" class="pt-4 pr-4"><StatusPill status={device.status} /></div>
        <div class="space-y-3 px-4 pb-4">
          <p class="text-xs text-surface-500">{device.ip || 'Sin IP'} · {device.model || 'MikroTik'}</p>
          <div class="grid grid-cols-2 gap-2 text-center">
            <div class="rounded-lg border border-white/5 bg-white/[0.025] px-2 py-2">
              <p class="tabular text-sm font-semibold text-amber-300">{device.cpuPct === undefined ? '—' : `${device.cpuPct}%`}</p>
              <p class="text-[10px] uppercase tracking-wide text-surface-500">CPU</p>
            </div>
            <div class="rounded-lg border border-white/5 bg-white/[0.025] px-2 py-2">
              <p class="tabular text-sm font-semibold text-sky-300">{device.memoryPct === undefined ? '—' : `${device.memoryPct}%`}</p>
              <p class="text-[10px] uppercase tracking-wide text-surface-500">RAM</p>
            </div>
            <div class="rounded-lg border border-white/5 bg-white/[0.025] px-2 py-2">
              <p class="tabular text-xs font-semibold text-cyan-300">{formatBps(device.rxBps ?? 0)}</p>
              <p class="text-[10px] uppercase tracking-wide text-surface-500">RX</p>
            </div>
            <div class="rounded-lg border border-white/5 bg-white/[0.025] px-2 py-2">
              <p class="tabular text-xs font-semibold text-fuchsia-300">{formatBps(device.txBps ?? 0)}</p>
              <p class="text-[10px] uppercase tracking-wide text-surface-500">TX</p>
            </div>
          </div>
          <p class="text-[11px] text-surface-400">
            PPPoE: {device.pppoeTotal ? `${device.pppoeOnline ?? 0}/${device.pppoeTotal}` : '—'}
          </p>
        </div>
      </Card>
    </button>
  {/each}
</div>
