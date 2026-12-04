<script lang="ts">
  import { createEventDispatcher, onDestroy, onMount } from 'svelte';
  import DeviceDetailModal from './DeviceDetailModal.svelte';
  import TrendChart from '$lib/components/ui/TrendChart.svelte';
  import Sparkline from '$lib/components/ui/Sparkline.svelte';
  import OpticalPowerHistory from '$lib/components/optical/OpticalPowerHistory.svelte';
  import {
    fetchInterfaceTraffic,
    fetchLiveTraffic,
    type DeviceRow,
    type LiveTraffic,
    type TrafficContext
  } from '$lib/api/deviceDetails';
  import { TRAFFIC_RANGE_KEYS } from '$lib/config/trafficRanges';
  import { formatBps, formatTrafficBytes, toGbps } from '$lib/utils/format';
  import type { SeriesInfo } from '$lib/types';

  export let ctx: TrafficContext;

  const LIVE_MS = 5000;
  const dispatch = createEventDispatcher<{ close: void }>();

  let rangeKey = '1sem';
  let series: SeriesInfo[] = [];
  let daily: DeviceRow[] = [];
  let live: LiveTraffic | null = null;
  let warning = '';
  let loading = true;
  let rxHistory: number[] = [];
  let txHistory: number[] = [];
  let controller: AbortController | null = null;
  let liveController: AbortController | null = null;
  let livePending = false;
  let timer: ReturnType<typeof setInterval> | null = null;

  function timeOf(value: unknown): number {
    if (typeof value === 'number') return Math.abs(value) > 1e12 ? value / 1000 : value;
    const parsed = Date.parse(String(value));
    return Number.isNaN(parsed) ? Number.NaN : parsed / 1000;
  }

  async function loadHistory(): Promise<void> {
    const mine = new AbortController();
    controller?.abort();
    controller = mine;
    loading = true;
    warning = '';
    try {
      const result = await fetchInterfaceTraffic(ctx, rangeKey, mine.signal);
      const points = (field: 'rx_bps' | 'tx_bps') =>
        result.points
          .filter((point) => point[field] !== null && point[field] !== undefined)
          .map((point) => ({ time: timeOf(point.time), value: toGbps(Number(point[field])) }))
          .filter((point) => Number.isFinite(point.time))
          .slice(-500);
      if (mine.signal.aborted) return;
      series = [
        { id: 'rx', label: `RX · ${ctx.interfaceName}`, unit: 'Gbps', points: points('rx_bps') },
        { id: 'tx', label: `TX · ${ctx.interfaceName}`, unit: 'Gbps', points: points('tx_bps') }
      ];
      daily = result.daily;
    } catch {
      if (mine.signal.aborted) return;
      series = [];
      daily = [];
      warning = 'No se pudo cargar el histórico de tráfico.';
    } finally {
      if (!mine.signal.aborted) loading = false;
    }
  }

  async function pollLive(): Promise<void> {
    // Un tick no puede cancelar una lectura SNMP lenta: se omite y se espera al siguiente.
    if (livePending) return;
    livePending = true;
    const mine = new AbortController();
    liveController = mine;
    try {
      const result = await fetchLiveTraffic(ctx, mine.signal);
      if (mine.signal.aborted) return;
      live = result;
      if (!result.error) {
        rxHistory = [...rxHistory, toGbps(result.rx_bps)].slice(-40);
        txHistory = [...txHistory, toGbps(result.tx_bps)].slice(-40);
      }
    } catch {
      if (mine.signal.aborted) return;
      live = { rx_bps: 0, tx_bps: 0, ok: false, error: 'Lectura SNMP no disponible' };
    } finally {
      if (liveController === mine) {
        liveController = null;
        livePending = false;
      }
    }
  }

  onMount(() => {
    void loadHistory();
    void pollLive();
    timer = setInterval(() => void pollLive(), LIVE_MS);
  });

  onDestroy(() => {
    controller?.abort();
    liveController?.abort();
    liveController = null;
    livePending = false;
    if (timer) clearInterval(timer);
  });
</script>

<DeviceDetailModal zClass="z-[80]" on:close={() => dispatch('close')}>
  <div slot="header">
    <h2 class="text-lg font-semibold text-white">Tráfico · {ctx.interfaceName}</h2>
    <p class="mt-1 text-xs text-surface-400">
      {ctx.deviceName} · {ctx.deviceIp || 'sin IP'} · {ctx.deviceType}
    </p>
  </div>

  <div slot="meta" class="flex flex-wrap items-center gap-x-6 gap-y-2">
    <div>
      <p class="text-[10px] uppercase tracking-wide text-surface-500">RX en vivo</p>
      <p class="tabular font-semibold text-cyan-300">{live && !live.error ? formatBps(live.rx_bps) : '—'}</p>
      <div class="h-8 w-28"><Sparkline values={rxHistory} color="#22d3ee" height={32} /></div>
    </div>
    <div>
      <p class="text-[10px] uppercase tracking-wide text-surface-500">TX en vivo</p>
      <p class="tabular font-semibold text-fuchsia-300">{live && !live.error ? formatBps(live.tx_bps) : '—'}</p>
      <div class="h-8 w-28"><Sparkline values={txHistory} color="#e879f9" height={32} /></div>
    </div>
    <p class="text-[11px] text-surface-500">SNMP cada {LIVE_MS / 1000} s</p>
  </div>

  <div slot="toolbar" class="flex flex-wrap gap-1.5">
    {#each TRAFFIC_RANGE_KEYS as key (key)}
      <button
        type="button"
        class="rounded-md border px-2 py-1 text-[11px] transition {rangeKey === key
          ? 'border-sky-400/40 bg-sky-400/10 text-sky-200'
          : 'border-white/10 text-surface-400 hover:text-surface-200'}"
        on:click={() => {
          if (rangeKey !== key) {
            rangeKey = key;
            void loadHistory();
          }
        }}
      >{key}</button>
    {/each}
  </div>

  {#if warning}
    <p class="mb-3 rounded-lg border border-amber-400/20 bg-amber-400/5 px-3 py-2 text-xs text-amber-300">{warning}</p>
  {/if}
  {#if live?.error}
    <p class="mb-3 rounded-lg border border-amber-400/20 bg-amber-400/5 px-3 py-2 text-xs text-amber-300">{live.error}</p>
  {/if}
  {#if loading}
    <p class="py-6 text-center text-sm text-surface-500">Cargando histórico…</p>
  {:else if series.length}
    <TrendChart {series} height={260} />
  {:else}
    <p class="py-6 text-center text-sm text-surface-500">Sin muestras para el rango elegido.</p>
  {/if}

  {#if ctx.onuSerial}
    <div class="mt-5 border-t border-white/10 pt-4">
      <OpticalPowerHistory
        oltName={ctx.deviceName}
        onuSerial={ctx.onuSerial}
        compact
        defaultRange="1sem"
        title={`Potencia óptica · ${ctx.onuSerial}`}
      />
    </div>
  {/if}

  <section class="mt-5">
    <h3 class="mb-2 text-xs font-semibold uppercase tracking-wide text-surface-500">Consumo diario (últimos 7 días)</h3>
    {#if daily.length}
      <div class="overflow-x-auto">
        <table class="w-full min-w-[380px] text-left text-[11px]">
          <thead class="text-[10px] uppercase tracking-wide text-surface-500">
            <tr class="border-b border-white/10">
              <th class="px-2 py-1.5">Fecha</th>
              <th class="px-2 py-1.5">RX</th>
              <th class="px-2 py-1.5">TX</th>
              <th class="px-2 py-1.5">Total</th>
            </tr>
          </thead>
          <tbody>
            {#each daily as row, index (String(row.date ?? index))}
              <tr class="border-b border-white/5">
                <td class="px-2 py-1.5 text-surface-300">{row.date ?? '—'}</td>
                <td class="tabular px-2 py-1.5 text-cyan-300">{formatTrafficBytes(Number(row.rx_bytes ?? 0))}</td>
                <td class="tabular px-2 py-1.5 text-fuchsia-300">{formatTrafficBytes(Number(row.tx_bytes ?? 0))}</td>
                <td class="tabular px-2 py-1.5 text-surface-200">{formatTrafficBytes(Number(row.total ?? 0))}</td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    {:else}
      <p class="text-xs text-surface-500">Sin consumos diarios disponibles.</p>
    {/if}
  </section>
</DeviceDetailModal>
