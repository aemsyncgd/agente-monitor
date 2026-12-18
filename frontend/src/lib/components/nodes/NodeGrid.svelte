<script lang="ts">
  import type { NodeInfo } from '$lib/types';
  import Card from '$lib/components/ui/Card.svelte';
  import StatusPill from '$lib/components/ui/StatusPill.svelte';

  export let nodes: NodeInfo[] = [];
</script>

<div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
  {#each nodes as node (node.name)}
    <Card title={node.name} padded={false}>
      <div slot="actions" class="pt-4 pr-4"><StatusPill status={node.status} /></div>
      <div class="px-4 pb-4">
        <p class="mb-3 truncate text-xs text-surface-500">{node.description || 'Sin descripción'}</p>
        <div class="grid grid-cols-3 gap-2 text-center">
          <div class="rounded-lg border border-white/5 bg-white/[0.025] px-2 py-2">
            <p class="tabular text-base font-semibold text-sky-300">{node.mikrotikCount}</p>
            <p class="text-[10px] uppercase tracking-wide text-surface-500">MikroTik</p>
          </div>
          <div class="rounded-lg border border-white/5 bg-white/[0.025] px-2 py-2">
            <p class="tabular text-base font-semibold text-emerald-300">{node.oltCount}</p>
            <p class="text-[10px] uppercase tracking-wide text-surface-500">OLTs</p>
          </div>
          <div class="rounded-lg border border-white/5 bg-white/[0.025] px-2 py-2">
            <p class="tabular text-base font-semibold text-surface-200">{node.intervalSeconds ? `${node.intervalSeconds}s` : '—'}</p>
            <p class="text-[10px] uppercase tracking-wide text-surface-500">Intervalo</p>
          </div>
        </div>
        {#if node.olts.length}
          <ul class="mt-3 space-y-1 border-t border-white/5 pt-2 text-[11px] text-surface-400">
            {#each node.olts.slice(0, 3) as olt}
              <li class="flex justify-between gap-2">
                <span class="truncate">{olt.hostname || 'OLT'}</span>
                <span class="tabular shrink-0 text-surface-500">{olt.ip || '—'}</span>
              </li>
            {/each}
            {#if node.olts.length > 3}
              <li class="text-surface-500">+{node.olts.length - 3} OLTs más</li>
            {/if}
          </ul>
        {/if}
      </div>
    </Card>
  {/each}
</div>
