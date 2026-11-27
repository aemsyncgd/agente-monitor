<script lang="ts">
  import Card from '../ui/Card.svelte';
  import StatusPill from '../ui/StatusPill.svelte';
  import EmptyState from '../ui/EmptyState.svelte';
  import OltDetailModal from '$lib/components/nodes/OltDetailModal.svelte';
  import { snapshot } from '$lib/stores/snapshot';
  import type { OltInfo } from '$lib/types';

  $: olts = $snapshot.olts;
  let selected: OltInfo | null = null;

  function ratio(online: number | undefined, total: number | undefined): number {
    if (!total) return 0;
    return Math.min(100, Math.round(((online ?? 0) / total) * 100));
  }
</script>

<Card title="OLTs VSOL" subtitle="Estado, puertos PON y clientes en línea">
  {#if olts.length === 0}
    <EmptyState title="Sin OLTs" detail="El backend no reporta OLTs en el inventario actual." />
  {:else}
    <div class="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
      {#each olts as olt (olt.id)}
        <button
          type="button"
          class="rounded-lg border border-surface-700/70 bg-surface-850/60 p-3 text-left transition hover:-translate-y-0.5 hover:border-sky-400/30 focus:outline-none focus-visible:ring-2 focus-visible:ring-sky-400"
          aria-label="Ver detalle de {olt.name}"
          on:click={() => (selected = olt)}
        >
          <div class="flex items-start justify-between gap-2">
            <div class="min-w-0">
              <p class="truncate text-sm font-semibold text-surface-100">{olt.name}</p>
              <p class="truncate font-mono text-[11px] text-surface-500">{olt.ip ?? '—'} · {olt.model ?? 'VSOL'}</p>
            </div>
            <StatusPill status={olt.status} />
          </div>
          <div class="mt-3 flex items-baseline justify-between text-xs text-surface-400">
            <span>ONUs en línea</span>
            <span class="tabular font-semibold text-surface-100">{olt.onusOnline ?? 0}/{olt.onusTotal ?? 0}</span>
          </div>
          <div class="mt-1 h-1.5 overflow-hidden rounded-full bg-surface-700">
            <div class="h-full bg-ok" style="width: {ratio(olt.onusOnline, olt.onusTotal)}%"></div>
          </div>
          <div class="mt-3 grid grid-cols-3 gap-2 text-center text-[11px]">
            <div class="rounded bg-surface-800/70 py-1.5">
              <p class="text-surface-500">PON</p>
              <p class="tabular font-semibold text-surface-100">{olt.ponPorts ?? 0}</p>
            </div>
            <div class="rounded bg-surface-800/70 py-1.5">
              <p class="text-surface-500">CPU</p>
              <p class="tabular font-semibold text-surface-100">{olt.cpuPct ?? 0}%</p>
            </div>
            <div class="rounded bg-surface-800/70 py-1.5">
              <p class="text-surface-500">Anomalías</p>
              <p class="tabular font-semibold {olt.opticalWarnings ? 'text-warn' : 'text-ok'}">{olt.opticalWarnings ?? 0}</p>
            </div>
          </div>
        </button>
      {/each}
    </div>
  {/if}
</Card>

{#if selected}
  <OltDetailModal olt={selected} on:close={() => (selected = null)} />
{/if}
