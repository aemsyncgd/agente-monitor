<script lang="ts">
  import { onMount } from 'svelte';
  import SectionHeader from '$lib/components/layout/SectionHeader.svelte';
  import DeviceTable from '$lib/components/devices/DeviceTable.svelte';
  import DeviceFormModal from '$lib/components/devices/DeviceFormModal.svelte';
  import NodeFormModal from '$lib/components/devices/NodeFormModal.svelte';
  import NetworkMap from '$lib/components/devices/NetworkMap.svelte';
  import {
    deleteManagedDevice,
    deleteNodeRecord,
    fetchManagedInventory
  } from '$lib/api/deviceAdmin';
  import { fetchNodes } from '$lib/api/endpoints';
  import { buildMapSelection, buildTopology, filterManagedDevices, resolveDeviceStatus } from '$lib/devices/topology';
  import { refreshNow, snapshot } from '$lib/stores/snapshot';
  import { toast } from '$lib/stores/ui';
  import type { ManagedDevice, ManagedInventory, ManagedKind, NodeInfo } from '$lib/types';

  const VIEW_KEY = 'device_view';

  let view: 'list' | 'map' = 'list';
  let query = '';
  let filter: 'all' | ManagedKind = 'all';
  let inventory: ManagedInventory = { mikrotiks: [], olts: [], pingOkByIp: {} };
  let nodes: NodeInfo[] = [];
  let loading = true;
  let formKind: ManagedKind | null = null;
  let editingDevice: ManagedDevice | null = null;
  let nodeModal = false;
  let editingNode: NodeInfo | null = null;
  let selectedId: string | null = null;
  let controller: AbortController | null = null;

  onMount(() => {
    try {
      const raw = localStorage.getItem(VIEW_KEY);
      if (raw === 'map' || raw === 'list') view = raw;
    } catch {
      /* almacenamiento no disponible */
    }
    void reload();
    return () => controller?.abort();
  });

  async function reload(): Promise<void> {
    controller?.abort();
    controller = new AbortController();
    loading = true;
    const [nextInventory, nextNodes] = await Promise.all([
      fetchManagedInventory(controller.signal),
      fetchNodes(controller.signal).catch(() => nodes)
    ]);
    inventory = nextInventory;
    nodes = nextNodes;
    loading = false;
  }

  async function refresh(): Promise<void> {
    await reload();
    await refreshNow();
  }

  function setView(next: 'list' | 'map'): void {
    view = next;
    try {
      localStorage.setItem(VIEW_KEY, next);
    } catch {
      /* almacenamiento no disponible */
    }
  }

  function openDevice(kind: ManagedKind, device: ManagedDevice | null): void {
    formKind = kind;
    editingDevice = device;
  }

  function openNode(node: NodeInfo | null): void {
    editingNode = node;
    nodeModal = true;
  }

  async function removeDevice(device: ManagedDevice): Promise<void> {
    if (!window.confirm(`¿Eliminar ${device.hostname || device.ip} (${device.ip})?`)) return;
    try {
      await deleteManagedDevice(device.kind, device.ip);
      toast('Equipo eliminado', 'success');
      await refresh();
    } catch (error) {
      toast(`No se pudo eliminar: ${error instanceof Error ? error.message : String(error)}`, 'error');
    }
  }

  async function removeNode(node: NodeInfo): Promise<void> {
    if (
      !window.confirm(
        `¿Eliminar el nodo ${node.name}? Se eliminan sus ${node.mikrotikCount} MikroTik y ${node.oltCount} OLT.`
      )
    ) return;
    try {
      await deleteNodeRecord(node.name);
      toast('Nodo eliminado', 'success');
      await refresh();
    } catch (error) {
      toast(`No se pudo eliminar el nodo: ${error instanceof Error ? error.message : String(error)}`, 'error');
    }
  }

  async function afterSave(): Promise<void> {
    formKind = null;
    editingDevice = null;
    nodeModal = false;
    editingNode = null;
    await refresh();
  }

  $: allDevices = [...inventory.mikrotiks, ...inventory.olts];
  $: visible = filterManagedDevices(allDevices, query, filter);
  $: onlineCount = allDevices.filter((device) => {
    const state = resolveDeviceStatus(device, device.pingOk);
    return state === 'online' || state === 'ping';
  }).length;
  $: topology = buildTopology(allDevices);
  $: selection = selectedId ? buildMapSelection(topology, selectedId, $snapshot) : null;
  $: selectedNode = selection ? topology.nodesMap[selection.node.id] : null;
  $: mapCounts = {
    online: topology.nodes.filter((node) => node.status === 'online').length,
    ping: topology.nodes.filter((node) => node.status === 'ping').length,
    down: topology.nodes.filter((node) => node.status === 'down').length
  };
</script>

<svelte:head><title>Dispositivos · Agente Monitor</title></svelte:head>

<SectionHeader
  description="Gestión de equipos y nodos del menú Dispositivos: listado, alta, edición, borrado y mapa de red según la configuración."
  stats={[
    { label: 'Equipos', value: allDevices.length },
    { label: 'MikroTik', value: inventory.mikrotiks.length },
    { label: 'OLTs', value: inventory.olts.length },
    { label: 'Activos', value: onlineCount, tone: 'ok' },
    { label: 'Nodos', value: nodes.length }
  ]}
/>

<div class="panel min-w-0 overflow-hidden">
  <div class="panel-header flex-wrap">
    <div class="flex gap-1 rounded-lg border border-surface-700 bg-surface-850 p-0.5 text-xs">
      <button
        type="button"
        class="rounded-md px-2 py-1 transition {view === 'list' ? 'bg-surface-700 text-white' : 'text-surface-400 hover:text-surface-200'}"
        on:click={() => setView('list')}
      >Lista</button>
      <button
        type="button"
        class="rounded-md px-2 py-1 transition {view === 'map' ? 'bg-surface-700 text-white' : 'text-surface-400 hover:text-surface-200'}"
        on:click={() => setView('map')}
      >Mapa</button>
    </div>
    <div class="flex flex-wrap items-center gap-2">
      <input
        class="input !w-48 !py-1 text-xs"
        bind:value={query}
        placeholder="Buscar IP, hostname, rol…"
      />
      <select class="input !w-auto !py-1 text-xs" bind:value={filter}>
        <option value="all">Todos</option>
        <option value="mikrotik">MikroTik</option>
        <option value="olt">OLTs</option>
      </select>
      <button type="button" class="btn !py-1 !text-xs" on:click={() => openDevice('mikrotik', null)}>
        + MikroTik
      </button>
      <button type="button" class="btn !py-1 !text-xs" on:click={() => openDevice('olt', null)}>
        + OLT
      </button>
      <button type="button" class="btn !py-1 !text-xs" on:click={() => openNode(null)}>
        + Nuevo nodo
      </button>
    </div>
  </div>

  <div class="p-4">
    {#if view === 'map'}
      <div class="mb-3 flex flex-wrap items-center gap-2 text-[11px]">
        <span class="rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-emerald-300">Online {mapCounts.online}</span>
        <span class="rounded border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-amber-300">Ping {mapCounts.ping}</span>
        <span class="rounded border border-rose-500/30 bg-rose-500/10 px-2 py-0.5 text-rose-300">Caídos {mapCounts.down}</span>
        <span class="text-surface-500">Seleccionado: {selectedNode?.label ?? '—'}</span>
      </div>
      <NetworkMap
        {topology}
        {selection}
        {query}
        onSelect={(id) => (selectedId = id)}
        onClear={() => (selectedId = null)}
      />
    {:else if view === 'list'}
      {#if loading}
        <p class="py-8 text-center text-sm text-surface-400">Cargando inventario…</p>
      {:else}
        <DeviceTable
          devices={visible}
          onEdit={(device) => openDevice(device.kind, device)}
          onDelete={removeDevice}
        />
      {/if}

      <div class="mt-4">
        <div class="mb-2 flex items-center justify-between">
          <h2 class="panel-title">Nodos configurados</h2>
        </div>
        <div class="flex flex-wrap gap-2">
          {#each nodes as node (node.name)}
            <div class="flex items-center gap-2 rounded-lg border border-surface-700/70 bg-surface-850/60 px-3 py-2 text-xs">
              <div>
                <p class="font-medium text-surface-100">{node.name}</p>
                <p class="text-[11px] text-surface-500">
                  {node.mikrotikCount} MikroTik · {node.oltCount} OLT · {node.intervalSeconds}s
                </p>
              </div>
              <button type="button" class="btn !px-2 !py-0.5 !text-[11px]" on:click={() => openNode(node)}>
                Editar
              </button>
              <button
                type="button"
                class="btn btn-danger !px-2 !py-0.5 !text-[11px]"
                on:click={() => removeNode(node)}
              >
                Eliminar
              </button>
            </div>
          {:else}
            <p class="text-xs text-surface-500">No hay nodos configurados.</p>
          {/each}
        </div>
      </div>
    {/if}
  </div>
</div>

{#if formKind}
  <DeviceFormModal
    kind={formKind}
    device={editingDevice}
    {nodes}
    onClose={() => {
      formKind = null;
      editingDevice = null;
    }}
    onSaved={afterSave}
  />
{/if}

{#if nodeModal}
  <NodeFormModal
    node={editingNode}
    onClose={() => {
      nodeModal = false;
      editingNode = null;
    }}
    onSaved={afterSave}
  />
{/if}
