<script lang="ts">
  import { createEventDispatcher, onDestroy, onMount } from 'svelte';
  import type { MikrotikInfo } from '$lib/types';
  import DeviceDetailModal from './DeviceDetailModal.svelte';
  import InterfaceTrafficModal from './InterfaceTrafficModal.svelte';
  import type { TrafficContext } from '$lib/api/deviceDetails';
  import {
    DEFAULT_IFACE_COLUMNS,
    IFACE_COLUMNS,
    ifaceCell,
    visibleIfaceColumns,
    type IfaceRow
  } from '$lib/config/deviceColumns';
  import { fetchMikrotikInterfaces, deviceDetailsWarning } from '$lib/api/deviceDetails';
  import { formatBps, formatClock, formatNum, formatUptime } from '$lib/utils/format';

  export let device: MikrotikInfo;

  const COLUMNS_KEY = 'mk_iface_columns';
  $: detailsKey = `mikrotik:${device.ip || device.name}`;
  const dispatch = createEventDispatcher<{
    close: void;
    traffic: {
      deviceType: 'mikrotik';
      deviceIp: string;
      deviceName: string;
      interfaceName: string;
      interfaceIndex?: string;
    };
  }>();

  let interfaces: IfaceRow[] = [];
  let selectedColumns: string[] = [...DEFAULT_IFACE_COLUMNS];
  let loading = true;
  let search = '';
  let trafficCtx: TrafficContext | null = null;
  let controller: AbortController | null = null;

  $: columns = visibleIfaceColumns(selectedColumns);
  $: filtered = interfaces.filter((row) =>
    String(row.interface_name ?? row.name ?? '')
      .toLowerCase()
      .includes(search.trim().toLowerCase())
  );

  onMount(() => {
    try {
      const raw = localStorage.getItem(COLUMNS_KEY);
      if (raw) {
        const parsed: unknown = JSON.parse(raw);
        if (Array.isArray(parsed)) {
          selectedColumns = parsed.filter((key): key is string => typeof key === 'string');
        }
      }
    } catch {
      selectedColumns = [...DEFAULT_IFACE_COLUMNS];
    }
    controller = new AbortController();
    fetchMikrotikInterfaces(device.name, device.ip ?? '', controller.signal)
      .then((rows) => (interfaces = rows))
      .catch(() => {})
      .finally(() => (loading = false));
  });

  onDestroy(() => controller?.abort());

  function toggleColumn(key: string): void {
    selectedColumns = selectedColumns.includes(key)
      ? selectedColumns.filter((item) => item !== key)
      : IFACE_COLUMNS.map((item) => item.key).filter(
          (item) => selectedColumns.includes(item) || item === key
        );
    try {
      localStorage.setItem(COLUMNS_KEY, JSON.stringify(selectedColumns));
    } catch {
      /* almacenamiento no disponible */
    }
  }

  function openTraffic(row: IfaceRow): void {
    const interfaceName = String(row.interface_name ?? row.name ?? '');
    if (!interfaceName) return;
    const interfaceIndex = row.interface_index === undefined ? undefined : String(row.interface_index);
    trafficCtx = {
      deviceType: 'mikrotik',
      deviceIp: device.ip ?? '',
      deviceName: device.name,
      interfaceName,
      ...(interfaceIndex ? { interfaceIndex } : {})
    };
    dispatch('traffic', {
      deviceType: 'mikrotik',
      deviceIp: trafficCtx.deviceIp,
      deviceName: trafficCtx.deviceName,
      interfaceName: trafficCtx.interfaceName,
      ...(trafficCtx.interfaceIndex ? { interfaceIndex: trafficCtx.interfaceIndex } : {})
    });
  }
</script>

<DeviceDetailModal zClass="z-[70]" on:close={() => dispatch('close')}>
  <div slot="header">
    <div class="flex flex-wrap items-center gap-3">
      <h2 class="text-lg font-semibold text-white">{device.name}</h2>
      <span class="rounded-md border border-emerald-400/30 px-2 py-0.5 text-[10px] font-bold text-emerald-300">
        {device.status === 'ok' ? 'ONLINE' : 'OFFLINE'}
      </span>
      <span class="text-xs text-surface-400">{device.ip || 'Sin IP'}</span>
    </div>
    <div class="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-surface-400">
      <span>CPU <b class="text-amber-300">{device.cpuPct ?? '—'}%</b></span>
      <span>RAM <b class="text-sky-300">{device.memoryPct ?? '—'}%</b></span>
      <span>RX <b class="text-cyan-300">{formatBps(device.rxBps ?? 0)}</b></span>
      <span>TX <b class="text-fuchsia-300">{formatBps(device.txBps ?? 0)}</b></span>
      <span>PPPoE <b class="text-surface-200">{device.pppoeTotal ? `${device.pppoeOnline ?? 0}/${device.pppoeTotal}` : '—'}</b></span>
    </div>
  </div>

  <div slot="meta" class="flex flex-wrap gap-x-5 gap-y-1">
    <span>Modelo: <b class="text-surface-200">{device.model || '—'}</b></span>
    <span>Firmware: <b class="text-surface-200">{device.firmware || '—'}</b></span>
    <span>Serial: <b class="text-surface-200">{device.serial || '—'}</b></span>
    <span>Uptime HW: <b class="text-surface-200">{formatUptime(device.uptimeHw)}</b></span>
    <span>Uptime red: <b class="text-surface-200">{formatUptime(device.uptimeNet)}</b></span>
    <span>Consulta: <b class="text-surface-200">{formatClock(device.time)}</b></span>
    <span>Interfaces: <b class="text-surface-200">{interfaces.length}</b></span>
  </div>

  <div slot="toolbar" class="space-y-2">
    <div class="flex flex-wrap items-center gap-1.5">
      {#each IFACE_COLUMNS as column (column.key)}
        <button
          type="button"
          class="rounded-md border px-2 py-0.5 text-[10px] transition {selectedColumns.includes(column.key)
            ? 'border-sky-400/40 bg-sky-400/10 text-sky-200'
            : 'border-white/10 text-surface-500 hover:text-surface-200'}"
          on:click={() => toggleColumn(column.key)}
        >
          {column.label}
        </button>
      {/each}
    </div>
    <input
      type="search"
      bind:value={search}
      placeholder="Buscar interfaz…"
      class="w-full max-w-sm rounded-lg border border-white/10 bg-white/5 px-3 py-1.5 text-xs text-surface-200 outline-none focus:border-sky-400/40"
    />
  </div>

  {#if loading}
    <p class="py-6 text-center text-sm text-surface-500">Cargando interfaces…</p>
  {:else if deviceDetailsWarning(detailsKey)}
    <p class="mb-3 rounded-lg border border-amber-400/20 bg-amber-400/5 px-3 py-2 text-xs text-amber-300">
      {deviceDetailsWarning(detailsKey)}
    </p>
  {/if}

  <div class="overflow-x-auto">
    <table class="w-full min-w-[900px] text-left text-[11px]">
      <thead class="sticky top-0 z-10 bg-[#0b1120] text-[10px] uppercase tracking-wide text-surface-500">
        <tr>
          {#each columns as column (column.key)}
            <th class="whitespace-nowrap border-b border-white/10 px-2 py-2" title={column.title ?? column.label}>{column.label}</th>
          {/each}
          <th class="border-b border-white/10 px-2 py-2">Tráfico</th>
        </tr>
      </thead>
      <tbody>
        {#each filtered as row, index (row.interface_name ?? row.name ?? index)}
          <tr class="border-b border-white/5 hover:bg-white/[0.03]">
            {#each columns as column (column.key)}
              <td class="whitespace-nowrap px-2 py-1.5 tabular {column.tone?.(row) ?? 'text-surface-300'}">
                {ifaceCell(column, row)}
              </td>
            {/each}
            <td class="px-2 py-1.5">
              <button
                type="button"
                class="rounded border border-sky-400/30 px-2 py-0.5 text-[10px] text-sky-300 transition hover:bg-sky-400/10"
                on:click={() => openTraffic(row)}
              >Ver</button>
            </td>
          </tr>
        {/each}
      </tbody>
    </table>
    {#if !filtered.length}
      <p class="py-6 text-center text-sm text-surface-500">Sin interfaces para este equipo.</p>
    {/if}
  </div>
  <p class="mt-2 text-[10px] text-surface-500">
    RX/TX totales son bytes acumulados desde el reinicio; las tasas son bits por segundo. {formatNum(interfaces.length)} filas.
  </p>
</DeviceDetailModal>

{#if trafficCtx}
  <InterfaceTrafficModal ctx={trafficCtx} on:close={() => (trafficCtx = null)} />
{/if}
