<script lang="ts">
  import { createEventDispatcher, onDestroy, onMount } from 'svelte';
  import type { OltInfo } from '$lib/types';
  import DeviceDetailModal from './DeviceDetailModal.svelte';
  import StatusPill from '$lib/components/ui/StatusPill.svelte';
  import InterfaceTrafficModal from './InterfaceTrafficModal.svelte';
  import {
    fetchOltDetails,
    deviceDetailsWarning,
    type DeviceRow,
    type TrafficContext
  } from '$lib/api/deviceDetails';
  import { groupPons, ponUp, type PonGroup } from '$lib/utils/olt';
  import { formatBps, formatClock, formatNum, formatUptime } from '$lib/utils/format';

  export let olt: OltInfo;

  const dispatch = createEventDispatcher<{
    close: void;
    traffic: {
      deviceType: 'olt';
      deviceIp: string;
      deviceName: string;
      interfaceName: string;
      interfaceIndex?: string;
    };
  }>();

  let interfaces: DeviceRow[] = [];
  let power: DeviceRow[] = [];
  let clients: DeviceRow[] = [];
  let search = '';
  let expanded: Record<string, boolean> = {};
  let loading = true;
  let trafficCtx: TrafficContext | null = null;
  let controller: AbortController | null = null;

  $: detailsKey = `olt:${olt.name}`;
  $: groups = groupPons(interfaces, power, clients, search);
  $: geRows = interfaces.filter((row) => String(row.interface_type ?? '').toUpperCase() === 'GE');
  $: geRx = geRows.reduce((sum, row) => sum + Number(row.rx_bps ?? 0), 0);
  $: geTx = geRows.reduce((sum, row) => sum + Number(row.tx_bps ?? 0), 0);

  onMount(() => {
    controller = new AbortController();
    fetchOltDetails(olt.name, controller.signal)
      .then((details) => {
        interfaces = details.interfaces;
        power = details.power;
        clients = details.clients;
      })
      .catch(() => {})
      .finally(() => (loading = false));
  });

  onDestroy(() => controller?.abort());

  function statusLabel(status: number): string {
    if (status === 3) return 'Activo';
    if ([1, 4, 6].includes(status)) return 'Caído';
    return 'N/A';
  }

  function statusClass(status: number): string {
    if (status === 3) return 'bg-emerald-500/15 text-emerald-300';
    if ([1, 4, 6].includes(status)) return 'bg-red-500/15 text-red-300';
    return 'bg-white/5 text-surface-400';
  }

  function powerText(value: number | null): string {
    return value === null || !Number.isFinite(value) ? '—' : `${value.toFixed(1)} dBm`;
  }

  function openTraffic(interfaceName: string, interfaceIndex?: string, onuSerial?: string): void {
    if (!interfaceName) return;
    trafficCtx = {
      deviceType: 'olt',
      deviceIp: olt.ip ?? '',
      deviceName: olt.name,
      interfaceName,
      ...(interfaceIndex ? { interfaceIndex } : {}),
      ...(onuSerial ? { onuSerial } : {})
    };
    dispatch('traffic', {
      deviceType: 'olt',
      deviceIp: trafficCtx.deviceIp,
      deviceName: trafficCtx.deviceName,
      interfaceName: trafficCtx.interfaceName,
      ...(trafficCtx.interfaceIndex ? { interfaceIndex: trafficCtx.interfaceIndex } : {}),
      ...(trafficCtx.onuSerial ? { onuSerial: trafficCtx.onuSerial } : {})
    });
  }

  function setAll(open: boolean): void {
    expanded = Object.fromEntries(groups.map((group) => [group.pon, open]));
  }
</script>

<DeviceDetailModal zClass="z-[70]" on:close={() => dispatch('close')}>
  <div slot="header">
    <div class="flex flex-wrap items-center gap-3">
      <h2 class="text-lg font-semibold text-white">{olt.name}</h2>
      <StatusPill status={olt.status} />
      <span class="text-xs text-surface-400">{olt.ip ?? '—'}</span>
    </div>
    <div class="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-surface-400">
      <span>CPU <b class="text-amber-300">{olt.cpuPct === undefined ? '—' : `${olt.cpuPct}%`}</b></span>
      <span>RAM <b class="text-sky-300">{olt.memoryPct === undefined ? '—' : `${olt.memoryPct}%`}</b></span>
      <span>Temp <b class="text-surface-200">{olt.tempC === undefined ? '—' : `${olt.tempC}°C`}</b></span>
      <span>ONUs <b class="text-emerald-300">{olt.onusOnline ?? 0}/{olt.onusTotal ?? 0}</b></span>
      <span>GE RX <b class="text-cyan-300">{formatBps(geRx)}</b></span>
      <span>GE TX <b class="text-fuchsia-300">{formatBps(geTx)}</b></span>
    </div>
  </div>

  <div slot="meta" class="flex flex-wrap gap-x-5 gap-y-1">
    <span>Modelo: <b class="text-surface-200">{olt.modelo || olt.model || '—'}</b></span>
    <span>Nodo: <b class="text-surface-200">{olt.node || '—'}</b></span>
    <span>sysName: <b class="text-surface-200">{olt.sysName || '—'}</b></span>
    <span>Uptime: <b class="text-surface-200">{formatUptime(olt.uptime)}</b></span>
    <span>Consulta: <b class="text-surface-200">{formatClock(olt.time)}</b></span>
    <span>GE: <b class="text-surface-200">{geRows.length}</b></span>
    <span>PON: <b class="text-surface-200">{groups.length}</b></span>
    <span>ONUs: <b class="text-surface-200">{clients.length}</b></span>
  </div>

  <div slot="toolbar" class="flex flex-wrap items-center gap-2">
    <input
      type="search"
      bind:value={search}
      placeholder="Buscar por serial, ONU, PON o MAC…"
      class="w-full max-w-md rounded-lg border border-white/10 bg-white/5 px-3 py-1.5 text-xs text-surface-200 outline-none focus:border-sky-400/40"
    />
    <button type="button" class="rounded-md border border-white/10 px-2 py-1 text-[11px] text-surface-300 transition hover:bg-white/10" on:click={() => setAll(true)}>Expandir todo</button>
    <button type="button" class="rounded-md border border-white/10 px-2 py-1 text-[11px] text-surface-300 transition hover:bg-white/10" on:click={() => setAll(false)}>Colapsar todo</button>
  </div>

  {#if loading}
    <p class="py-6 text-center text-sm text-surface-500">Cargando enlaces de la OLT…</p>
  {:else if deviceDetailsWarning(detailsKey)}
    <p class="mb-3 rounded-lg border border-amber-400/20 bg-amber-400/5 px-3 py-2 text-xs text-amber-300">{deviceDetailsWarning(detailsKey)}</p>
  {/if}

  <section class="mb-5">
    <h3 class="mb-2 text-xs font-semibold uppercase tracking-wide text-surface-500">Enlaces GE</h3>
    {#if geRows.length}
      <div class="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
        {#each geRows as row, index (String(row.interface_name ?? index))}
          <div class="rounded-lg border border-white/10 bg-white/[0.025] p-3">
            <div class="flex items-center justify-between gap-2">
              <p class="truncate text-xs font-semibold text-surface-200">{row.interface_name ?? 'GE'}</p>
              <button
                type="button"
                class="rounded border border-sky-400/30 px-2 py-0.5 text-[10px] text-sky-300 transition hover:bg-sky-400/10"
                on:click={() => openTraffic(String(row.interface_name ?? ''), row.interface_index === undefined ? undefined : String(row.interface_index))}
              >Tráfico</button>
            </div>
            <div class="mt-2 flex justify-between text-[11px]">
              <span class="text-cyan-300">RX {formatBps(Number(row.rx_bps ?? 0))}</span>
              <span class="text-fuchsia-300">TX {formatBps(Number(row.tx_bps ?? 0))}</span>
            </div>
          </div>
        {/each}
      </div>
    {:else}
      <p class="text-xs text-surface-500">Sin enlaces GE reportados.</p>
    {/if}
  </section>

  <section>
    <h3 class="mb-2 text-xs font-semibold uppercase tracking-wide text-surface-500">PONs y ONUs</h3>
    <div class="overflow-x-auto">
      <table class="w-full min-w-[920px] text-left text-[11px]">
        <thead class="text-[10px] uppercase tracking-wide text-surface-500">
          <tr class="border-b border-white/10">
            <th class="px-2 py-2">PON</th>
            <th class="px-2 py-2">Estado</th>
            <th class="px-2 py-2">ONUs</th>
            <th class="px-2 py-2">RX / TX</th>
            <th class="px-2 py-2">Tráfico</th>
          </tr>
        </thead>
        {#each groups as group (group.pon)}
          <tbody class="border-b border-white/5">
            <tr class="hover:bg-white/[0.03]">
              <td class="px-2 py-1.5">
                <button type="button" class="font-semibold text-surface-200 hover:text-sky-300" on:click={() => (expanded[group.pon] = !expanded[group.pon])}>
                  {expanded[group.pon] ? '▾' : '▸'} {group.pon}
                </button>
              </td>
              <td class="px-2 py-1.5">
                <span class="rounded px-1.5 py-0.5 text-[10px] {ponUp(group) ? 'bg-emerald-500/15 text-emerald-300' : 'bg-red-500/15 text-red-300'}">
                  {ponUp(group) ? 'Up' : 'Down'}
                </span>
              </td>
              <td class="tabular px-2 py-1.5 text-surface-300">{group.online}/{group.total}</td>
              <td class="tabular px-2 py-1.5"><span class="text-cyan-300">{formatBps(group.rxBps)}</span> / <span class="text-fuchsia-300">{formatBps(group.txBps)}</span></td>
              <td class="px-2 py-1.5">
                <button type="button" class="rounded border border-sky-400/30 px-2 py-0.5 text-[10px] text-sky-300 transition hover:bg-sky-400/10" on:click={() => openTraffic(group.interfaceName, group.interfaceIndex)}>Ver</button>
              </td>
            </tr>
            {#if expanded[group.pon]}
              {#each group.onus as onu (onu.index + onu.serial)}
                <tr class="bg-white/[0.015] text-[10px]">
                  <td class="px-2 py-1.5 pl-6 text-surface-300">{onu.index} · {onu.name || 'ONU'}</td>
                  <td class="px-2 py-1.5"><span class="rounded px-1.5 py-0.5 {statusClass(onu.status)}">{statusLabel(onu.status)}</span></td>
                  <td class="px-2 py-1.5 text-surface-400">
                    {onu.serial || '—'} · {onu.model || '—'}<br />
                    Rx {powerText(onu.rxPower)} / Tx {powerText(onu.txPower)} · {onu.distance || '—'}<br />
                    MAC: {onu.macs.join(', ') || '—'}
                  </td>
                  <td class="tabular px-2 py-1.5"><span class="text-cyan-300">{formatBps(onu.rxBps)}</span> / <span class="text-fuchsia-300">{formatBps(onu.txBps)}</span></td>
                  <td class="px-2 py-1.5">
                    <button type="button" class="rounded border border-white/10 px-2 py-0.5 text-[10px] text-surface-300 transition hover:bg-white/10" on:click={() => openTraffic(onu.interfaceName, undefined, onu.serial)}>Ver</button>
                  </td>
                </tr>
              {/each}
              {#if !group.onus.length}
                <tr><td colspan="5" class="px-2 py-2 text-surface-500">Sin ONUs en este PON.</td></tr>
              {/if}
            {/if}
          </tbody>
        {/each}
      </table>
      {#if !groups.length && !loading}
        <p class="py-6 text-center text-sm text-surface-500">Sin PONs para esta búsqueda.</p>
      {/if}
    </div>
  </section>
  <p class="mt-2 text-[10px] text-surface-500">{formatNum(clients.length)} clientes en la ubicación más reciente.</p>
</DeviceDetailModal>

{#if trafficCtx}
  <InterfaceTrafficModal ctx={trafficCtx} on:close={() => (trafficCtx = null)} />
{/if}
