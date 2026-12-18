<script lang="ts">
  import { onMount } from 'svelte';
  import SectionHeader from '$lib/components/layout/SectionHeader.svelte';
  import NodeGrid from '$lib/components/nodes/NodeGrid.svelte';
  import EmptyState from '$lib/components/ui/EmptyState.svelte';
  import { fetchNodes } from '$lib/api/endpoints';
  import type { NodeInfo } from '$lib/types';

  let nodes: NodeInfo[] = [];
  let warning = '';

  onMount(() => {
    const controller = new AbortController();
    fetchNodes(controller.signal)
      .then((value) => (nodes = value))
      .catch(() => (warning = 'No se pudo cargar el inventario de nodos.'));
    return () => controller.abort();
  });

  $: totalMikrotiks = nodes.reduce((sum, node) => sum + node.mikrotikCount, 0);
  $: totalOlts = nodes.reduce((sum, node) => sum + node.oltCount, 0);
</script>

<svelte:head><title>Nodos · Agente Monitor</title></svelte:head>

<SectionHeader
  description="Nodos del inventario real, con sus equipos MikroTik y OLT asociados."
  stats={[
    { label: 'Nodos', value: nodes.length },
    { label: 'MikroTik', value: totalMikrotiks },
    { label: 'OLTs', value: totalOlts }
  ]}
/>

{#if warning}
  <p class="mb-4 rounded-lg border border-amber-400/20 bg-amber-400/5 px-3 py-2 text-xs text-amber-300">{warning}</p>
{/if}

{#if nodes.length}
  <NodeGrid {nodes} />
{:else if !warning}
  <EmptyState title="Sin nodos" detail="El backend aún no entregó el inventario de nodos." />
{/if}
