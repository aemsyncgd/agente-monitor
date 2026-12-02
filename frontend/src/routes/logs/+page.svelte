<script lang="ts">
  import { onMount } from 'svelte';
  import SectionHeader from '$lib/components/layout/SectionHeader.svelte';
  import Card from '$lib/components/ui/Card.svelte';
  import Badge from '$lib/components/ui/Badge.svelte';
  import EmptyState from '$lib/components/ui/EmptyState.svelte';
  import {
    logsState,
    refreshLogs,
    setLogsWindow,
    startLogsPolling,
    stopLogsPolling
  } from '$lib/stores/logs';
  import type { AlertInfo, ClientLogEvent, EquipmentLogEvent, LogSeverity } from '$lib/types';

  const WINDOWS = [
    { label: '1 h', minutes: 60 },
    { label: '6 h', minutes: 360 },
    { label: '24 h', minutes: 1440 },
    { label: '7 d', minutes: 10080 }
  ];

  let query = '';
  let severity: 'all' | LogSeverity = 'all';
  let group: 'all' | 'mikrotik' | 'olt' | 'other' = 'all';

  onMount(() => {
    startLogsPolling();
    return stopLogsPolling;
  });

  function matches(text: string): boolean {
    return !query || text.toLowerCase().includes(query.toLowerCase());
  }

  $: equipment = $logsState.equipment
    .filter((event: EquipmentLogEvent) => severity === 'all' || event.severity === severity)
    .filter((event: EquipmentLogEvent) => group === 'all' || event.group === group)
    .filter((event: EquipmentLogEvent) => matches(`${event.device} ${event.title} ${event.sample}`))
    .sort((a, b) => new Date(b.lastSeen).getTime() - new Date(a.lastSeen).getTime());

  interface ClientRow {
    id: string;
    severity: LogSeverity;
    device: string;
    title: string;
    detail: string;
    count: number;
    lastSeen: string;
    kind: 'ONU' | 'PPPoE' | 'Óptica';
  }

  $: clientRows = (
    [
      ...$logsState.clientsSyslog.map((event: ClientLogEvent): ClientRow => ({
        id: event.id,
        severity: event.severity,
        device: event.device,
        title: event.title,
        detail: event.detail,
        count: event.count,
        lastSeen: event.lastSeen,
        kind: event.category
      })),
      ...$logsState.clientsOptical.map((alert: AlertInfo): ClientRow => ({
        id: alert.id,
        severity: alert.severity,
        device: alert.source,
        title: alert.title,
        detail: alert.detail ?? '',
        count: 1,
        lastSeen: alert.timestamp,
        kind: 'Óptica'
      }))
    ] as ClientRow[]
  )
    .filter((row) => severity === 'all' || row.severity === severity)
    .filter((row) => matches(`${row.device} ${row.title} ${row.detail}`))
    .sort((a, b) => new Date(b.lastSeen).getTime() - new Date(a.lastSeen).getTime());

  $: criticalCount =
    $logsState.equipment.filter((event) => event.severity === 'critical').length +
    clientRows.filter((row) => row.severity === 'critical').length;

  function tone(value: LogSeverity): 'crit' | 'warn' | 'info' {
    return value === 'critical' ? 'crit' : value === 'warning' ? 'warn' : 'info';
  }

  function severityLabel(value: LogSeverity): string {
    return value === 'critical' ? 'crítico' : value === 'warning' ? 'aviso' : 'info';
  }

  function stamp(iso: string): string {
    return new Date(iso).toLocaleString([], {
      day: '2-digit',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit'
    });
  }

  function groupLabel(value: string): string {
    if (value === 'mikrotik') return 'MikroTik';
    if (value === 'olt') return 'OLT';
    return 'Equipo';
  }
</script>

<svelte:head><title>Logs · Agente Monitor</title></svelte:head>

<SectionHeader
  description="Logs funcionales de los equipos (MikroTik, switch y OLT) y eventos que afectan a clientes: ONU (Dying Gasp, LOS, Offline, Online, BIP8), sesiones PPPoE y anomalías ópticas. Solo lectura."
  stats={[
    { label: 'Equipos', value: $logsState.equipment.length },
    { label: 'Clientes', value: clientRows.length },
    { label: 'Críticos', value: criticalCount, tone: 'crit' },
    { label: 'Explorados', value: $logsState.scanned }
  ]}
/>

<div class="mb-4 flex flex-wrap items-center gap-2">
  <div class="flex rounded-lg border border-surface-700/60 bg-surface-900/60 p-0.5">
    {#each WINDOWS as window}
      <button
        type="button"
        class="rounded-md px-3 py-1.5 text-xs transition-colors {$logsState.minutes === window.minutes
          ? 'bg-brand-500/20 font-semibold text-brand-300'
          : 'text-surface-400 hover:text-surface-200'}"
        on:click={() => setLogsWindow(window.minutes)}
      >
        {window.label}
      </button>
    {/each}
  </div>

  <select class="input max-w-[170px]" bind:value={severity} aria-label="Filtrar por severidad">
    <option value="all">Todas las severidades</option>
    <option value="critical">Críticos</option>
    <option value="warning">Avisos</option>
    <option value="info">Informativos</option>
  </select>

  <input
    class="input max-w-sm"
    bind:value={query}
    placeholder="Buscar equipo, evento o detalle…"
    aria-label="Buscar en logs"
  />

  <button
    type="button"
    class="rounded-lg border border-surface-700/60 px-3 py-2 text-xs text-surface-300 transition-colors hover:bg-surface-800/60 disabled:opacity-50"
    on:click={() => refreshLogs(true)}
    disabled={$logsState.loading}
  >
    {$logsState.loading ? 'Actualizando…' : 'Actualizar'}
  </button>
</div>

{#if $logsState.error}
  <div class="mb-4 rounded-xl border border-red-700/50 bg-red-950/20 px-4 py-3 text-sm text-red-300">
    {$logsState.error}
  </div>
{/if}

{#if $logsState.truncated}
  <div class="mb-4 rounded-xl border border-amber-700/40 bg-amber-950/15 px-4 py-3 text-xs text-amber-300">
    La ventana contiene más eventos de los que puede listar el panel. Se muestran los más recientes; reduzca la ventana para ver el detalle completo.
  </div>
{/if}

{#if $logsState.warnings.length}
  <div class="mb-4 rounded-xl border border-amber-700/40 bg-amber-950/15 px-4 py-3 text-xs text-amber-300">
    {$logsState.warnings.join(' · ')}
  </div>
{/if}

<div class="grid gap-4 xl:grid-cols-2">
  <Card
    title="Equipos"
    subtitle={`MikroTik, switch y OLT · ${$logsState.scanned} eventos explorados en la ventana`}
    padded={false}
  >
    <select
      slot="actions"
      class="input max-w-[150px]"
      bind:value={group}
      aria-label="Filtrar equipos por tipo"
    >
      <option value="all">Todos los equipos</option>
      <option value="mikrotik">MikroTik / switch</option>
      <option value="olt">OLTs</option>
    </select>
    <div class="max-h-[70vh] overflow-y-auto p-4">
      {#if equipment.length === 0}
        <EmptyState title="Sin logs de equipos" detail="No hay eventos que coincidan con los filtros actuales." />
      {:else}
        <ul class="divide-y divide-white/[0.06]">
          {#each equipment as event (event.id)}
            <li class="grid gap-2 py-3 first:pt-0 sm:grid-cols-[88px_1fr_auto]">
              <span class="font-mono text-[11px] text-slate-500">{stamp(event.lastSeen)}</span>
              <div class="min-w-0">
                <div class="flex flex-wrap items-center gap-2">
                  <Badge tone={tone(event.severity)} label={severityLabel(event.severity)} />
                  <span class="text-[10px] uppercase tracking-wider text-slate-500">{groupLabel(event.group)}</span>
                  <span class="font-mono text-[11px] text-slate-400">{event.device}</span>
                </div>
                <p class="mt-1 text-sm text-slate-200">{event.title}</p>
                {#if event.sample}
                  <p class="truncate text-xs text-slate-500" title={event.sample}>{event.sample}</p>
                {/if}
              </div>
              <span class="font-mono text-xs text-slate-400 sm:text-right">×{event.count}</span>
            </li>
          {/each}
        </ul>
      {/if}
    </div>
  </Card>

  <Card
    title="Clientes"
    subtitle="ONU (LOS · Offline · Dying Gasp · BIP8) · PPPoE + anomalías ópticas"
    padded={false}
  >
    <div class="max-h-[70vh] overflow-y-auto p-4">
      {#if clientRows.length === 0}
        <EmptyState title="Sin eventos de clientes" detail="No hay eventos que coincidan con los filtros actuales." />
      {:else}
        <ul class="divide-y divide-white/[0.06]">
          {#each clientRows as row (row.id)}
            <li class="grid gap-2 py-3 first:pt-0 sm:grid-cols-[88px_1fr_auto]">
              <span class="font-mono text-[11px] text-slate-500">{stamp(row.lastSeen)}</span>
              <div class="min-w-0">
                <div class="flex flex-wrap items-center gap-2">
                  <Badge tone={tone(row.severity)} label={severityLabel(row.severity)} />
                  <span class="text-[10px] uppercase tracking-wider text-slate-500">{row.kind}</span>
                  <span class="font-mono text-[11px] text-slate-400">{row.device}</span>
                </div>
                <p class="mt-1 text-sm text-slate-200">{row.title}</p>
                {#if row.detail}
                  <p class="truncate text-xs text-slate-500" title={row.detail}>{row.detail}</p>
                {/if}
              </div>
              {#if row.count > 1}
                <span class="font-mono text-xs text-slate-400 sm:text-right">×{row.count}</span>
              {:else}
                <span class="hidden sm:block"></span>
              {/if}
            </li>
          {/each}
        </ul>
      {/if}
    </div>
  </Card>
</div>

{#if $logsState.truncated}
  <p class="mt-3 text-[11px] text-amber-400/80">
    La ventana tiene más eventos de los que el backend puede escanear. Reduce el rango para verlos todos.
  </p>
{/if}
