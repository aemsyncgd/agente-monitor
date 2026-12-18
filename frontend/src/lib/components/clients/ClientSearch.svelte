<script lang="ts">
  import { onDestroy } from 'svelte';
  import Card from '../ui/Card.svelte';
  import { fetchClientDetail, fetchClientsFullBatch, parseClientQueries, searchClients } from '$lib/api/clients';
  import { buildClientsCsv, downloadCsv } from '$lib/utils/csv';
  import { clientServiceStatus } from '$lib/utils/client-status';
  import OpticalPowerHistory from '$lib/components/optical/OpticalPowerHistory.svelte';
  import type { ClientValue, ClientVitalResult } from '$lib/types/clients';

  let text = '';
  let loading = false;
  let exporting = false;
  let errorText = '';
  let truncated = false;
  let found = 0;
  let total = 0;
  let results: ClientVitalResult[] = [];
  let detail: ClientVitalResult | null = null;
  let detailLoading = false;
  let showPppoePass = false;
  let controller: AbortController | null = null;
  let exportController: AbortController | null = null;

  onDestroy(() => {
    controller?.abort();
    exportController?.abort();
  });

  function display(value: ClientValue): string {
    if (value === null || value === undefined || value === '') return '—';
    return String(value);
  }

  function num(value: ClientValue, digits = 0): string {
    const parsed = Number(value);
    if (!Number.isFinite(parsed)) return '—';
    return digits ? parsed.toFixed(digits) : String(Math.round(parsed));
  }

  /** Códigos de estado ONU igual que el dashboard clásico. */
  function onuLabel(value: ClientValue): string {
    const status = Number(value);
    if (status === 3) return 'Activo';
    if ([1, 4, 6].includes(status)) return 'Caído';
    return 'N/A';
  }

  function onuClass(value: ClientValue): string {
    const status = Number(value);
    if (status === 3) return 'border-ok/30 bg-ok/10 text-ok';
    if ([1, 4, 6].includes(status)) return 'border-crit/30 bg-crit/10 text-crit';
    return 'border-surface-600 bg-surface-800 text-surface-400';
  }

  function infraClass(value: ClientValue): string {
    if (value === 'up') return 'border-ok/30 bg-ok/10 text-ok';
    if (value === 'down') return 'border-crit/30 bg-crit/10 text-crit';
    return 'border-surface-600 bg-surface-800 text-surface-400';
  }

  function stamp(value: ClientValue): string {
    if (!value) return '';
    const date = new Date(String(value));
    if (Number.isNaN(date.getTime())) return String(value);
    return date.toLocaleString([], {
      day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit'
    });
  }

  function historyBars(): Array<{ down: boolean; height: string }> {
    const samples = detail?.historico_30d?.muestras ?? [];
    return samples.map((sample) => {
      const down = [1, 4, 6].includes(Number(sample.status));
      return { down, height: down ? 'h-full' : 'h-2' };
    });
  }

  function exportFilename(): string {
    const now = new Date();
    const pad = (n: number) => String(n).padStart(2, '0');
    const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}`;
    return `clientes_export_${stamp}.csv`;
  }

  async function exportCsv(): Promise<void> {
    if (exporting || !results.length) return;
    exportController?.abort();
    exportController = new AbortController();
    exporting = true;
    errorText = '';
    try {
      const visible = results;
      const queries = visible.map((result) => result.query);
      const full = await fetchClientsFullBatch(queries, exportController.signal);
      const byQuery = new Map(full.map((result) => [result.query, result]));
      const merged = visible.map((result) => byQuery.get(result.query) ?? result);
      downloadCsv(buildClientsCsv(merged), exportFilename());
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return;
      errorText = error instanceof Error ? error.message : 'Error al exportar CSV';
    } finally {
      exporting = false;
    }
  }

  async function runSearch(): Promise<void> {
    const queries = parseClientQueries(text);
    if (!queries.length || loading) return;
    controller?.abort();
    controller = new AbortController();
    loading = true;
    errorText = '';
    try {
      const data = await searchClients(queries, controller.signal);
      results = data.results;
      found = data.found;
      total = data.total;
      truncated = data.truncated;
    } catch (error) {
      results = [];
      found = 0;
      total = 0;
      truncated = false;
      errorText = error instanceof Error ? error.message : 'Error al buscar clientes';
    } finally {
      loading = false;
    }
  }

  async function openDetail(result: ClientVitalResult): Promise<void> {
    const ficha = result.ficha;
    if (!ficha) return;
    // Se muestra al instante con lo que ya trajo la búsqueda y se enriquece
    // en segundo plano; la ficha no parpadea mientras llega el detalle.
    detail = { query: result.query, found: true, ficha, historico_30d: {}, infraestructura: [] };
    detailLoading = true;
    showPppoePass = false;
    controller?.abort();
    controller = new AbortController();
    try {
      const fresh = await fetchClientDetail(String(ficha.serial_onu ?? result.query), controller.signal);
      if (fresh?.found) detail = fresh;
    } catch (error) {
      errorText = error instanceof Error ? error.message : 'Error al cargar el detalle';
    } finally {
      detailLoading = false;
    }
  }

  function closeDetail(): void {
    detail = null;
  }

  function handleKeydown(event: KeyboardEvent): void {
    if (event.key === 'Escape' && detail) closeDetail();
  }
</script>

<svelte:window on:keydown={handleKeydown} />

<Card title="Buscar cliente" subtitle="Serial ONU, nombre, documento, MAC o NAP · uno por línea, comas o punto y coma (máx. 20)">
  <textarea
    class="input min-h-[84px] resize-y font-mono"
    rows="3"
    bind:value={text}
    placeholder="Ej.: CMDCB00A2497&#10;Nombre del cliente&#10;12345678"
    on:keydown={(event) => {
      if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        void runSearch();
      }
    }}
  ></textarea>

  <div class="mt-3 flex flex-wrap items-center gap-3">
    <button type="button" class="btn btn-primary" disabled={loading || !text.trim()} on:click={() => void runSearch()}>
      {loading ? 'Buscando…' : 'Buscar'}
    </button>
    {#if results.length}
      <button type="button" class="btn" disabled={exporting || loading} on:click={() => void exportCsv()}>
        {exporting ? 'Exportando…' : 'Exportar CSV'}
      </button>
    {/if}
    {#if total}
      <span class="text-xs text-surface-400"><span class="tabular font-semibold text-surface-200">{found}</span> de <span class="tabular">{total}</span> encontrados</span>
    {/if}
  </div>

  {#if truncated}
    <p class="mt-2 text-xs text-warn">Solo se procesaron los primeros 20 términos.</p>
  {/if}
  {#if errorText}
    <p class="mt-2 text-xs text-crit">{errorText}</p>
  {/if}

  {#if results.length}
    <div class="mt-4 space-y-2">
      {#each results as result (result.query)}
        {@const ficha = result.ficha}
        <div class="rounded-lg border border-surface-700/70 bg-surface-850/60 p-3">
          {#if result.found && ficha}
            <div class="flex flex-wrap items-center gap-2">
              <span class="text-sm font-semibold text-surface-200">{display(ficha.nombre)}</span>
              <span class="font-mono text-xs text-surface-400">{display(ficha.serial_onu)}</span>
              <span class="rounded-full border px-1.5 py-0.5 text-[10px] font-semibold {onuClass(ficha.estado_onu)}">
                {onuLabel(ficha.estado_onu)}
              </span>
              {#if ficha.ubicacion_descuadrada}
                <span class="rounded-full border border-crit/30 bg-crit/10 px-1.5 py-0.5 text-[10px] font-semibold text-crit">Descuadrado</span>
              {/if}
            </div>
            <div class="mt-2 grid gap-x-4 gap-y-1 text-xs text-surface-400 sm:grid-cols-3">
              <div><span class="text-surface-500">OLT</span> <span class="font-mono text-surface-300">{display(ficha.olt)}</span></div>
              <div><span class="text-surface-500">PON</span> <span class="font-mono text-surface-300">{display(ficha.pon_port)}</span></div>
              <div><span class="text-surface-500">NAP</span> <span class="font-mono text-surface-300">{display(ficha.nap)}</span></div>
              <div>
                <span class="text-surface-500">Rx</span>
                <span class="font-mono {Number(ficha.rx_power) < -28 ? 'text-crit' : 'text-surface-300'}">
                  {ficha.rx_power === null || ficha.rx_power === undefined ? '—' : `${ficha.rx_power} dBm`}
                </span>
              </div>
              <div><span class="text-surface-500">Tx</span> <span class="font-mono text-surface-300">{ficha.tx_power === null || ficha.tx_power === undefined ? '—' : `${ficha.tx_power} dBm`}</span></div>
              {#if ficha.mac}<div><span class="text-surface-500">MAC</span> <span class="font-mono text-warn/90">{display(ficha.mac)}</span></div>{/if}
            </div>
            <div class="mt-2">
              <button type="button" class="btn px-2.5 py-1 text-xs" on:click={() => void openDetail(result)}>Ver detalle</button>
            </div>
          {:else}
            <p class="text-sm text-surface-400">Sin resultados para <span class="font-mono text-surface-200">{result.query}</span></p>
          {/if}
        </div>
      {/each}
    </div>
  {:else if !loading && !errorText && text.trim()}
    <p class="mt-4 text-center text-sm text-surface-500">No se encontraron clientes.</p>
  {/if}
</Card>

{#if detail}
  <button
    type="button"
    class="fixed inset-0 z-[60] bg-black/70 backdrop-blur-sm"
    aria-label="Cerrar detalle del cliente"
    on:click={closeDetail}
  ></button>
  <div
    class="fixed left-1/2 top-1/2 z-[61] max-h-[90vh] w-[calc(100%-2rem)] max-w-2xl -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border border-surface-700 bg-surface-900 p-5 shadow-panel"
    role="dialog"
    aria-modal="true"
    aria-label="Detalle del cliente"
  >
    <div class="mb-4 flex items-center justify-between gap-3">
      <div>
        <h3 class="text-base font-semibold text-surface-200">Detalle del cliente</h3>
        <p class="text-xs text-surface-500">Ficha completa, histórico e infraestructura (datos reales).</p>
      </div>
      <button type="button" class="btn px-2 py-1" aria-label="Cerrar" on:click={closeDetail}>✕</button>
    </div>

    {#if detail.ficha}
      {@const ficha = detail.ficha}
      <div class="flex flex-wrap items-center gap-2">
        <span class="text-base font-semibold text-surface-200">{display(ficha.nombre)}</span>
        <span class="rounded-full border px-1.5 py-0.5 text-[10px] font-semibold {onuClass(ficha.estado_onu)}">
          {onuLabel(ficha.estado_onu)}
        </span>
      </div>
      <p class="text-xs text-surface-500">{display(ficha.documento)}</p>

      <div class="mt-4 grid gap-3 text-sm sm:grid-cols-2">
        <div class="sm:col-span-2">
          <p class="label mb-1">Dirección</p>
          <p class="text-surface-300">{display(ficha.direccion)}</p>
        </div>
        <div>
          <p class="label mb-1">Teléfono</p>
          <p class="text-surface-300">{display(ficha.telefono)}</p>
        </div>
        <div>
          <p class="label mb-1">PPPoE</p>
          <p class="font-mono text-xs text-surface-300">{display(ficha.usuario_pppoe)}</p>
        </div>
        {#if ficha.clave_pppoe !== null && ficha.clave_pppoe !== undefined}
          <div>
            <p class="label mb-1">Clave PPPoE</p>
            <div class="flex items-center gap-2">
              <span class="font-mono text-xs text-surface-300">{showPppoePass ? display(ficha.clave_pppoe) : '••••••••'}</span>
              <button type="button" class="text-xs text-info hover:text-blue-300" on:click={() => (showPppoePass = !showPppoePass)}>
                {showPppoePass ? 'Ocultar' : 'Mostrar'}
              </button>
            </div>
          </div>
        {/if}
        <div>
          <p class="label mb-1">IP de servicio</p>
          <p class="font-mono text-xs text-surface-300">{display(ficha.ip_servicio ?? ficha.ip)}</p>
        </div>
        <div>
          <p class="label mb-1">Estado del servicio</p>
          <p class="text-surface-300">{display(clientServiceStatus(ficha))}</p>
        </div>
        <div class="sm:col-span-2">
          <p class="label mb-1">ONU</p>
          <p class="font-mono text-xs text-surface-300">
            {display(ficha.serial_onu)}
            {#if ficha.onu_model}<span class="ml-2 text-surface-500">{display(ficha.onu_model)}</span>{/if}
          </p>
        </div>
        <div>
          <p class="label mb-1">MAC</p>
          <p class="font-mono text-xs text-surface-300">{display(ficha.mac)}</p>
        </div>
        <div>
          <p class="label mb-1">NAP / Zona</p>
          <p class="text-xs text-surface-300">
            {display(ficha.nap)}{#if ficha.zona}<span class="ml-1 text-surface-500">· {display(ficha.zona)}</span>{/if}
          </p>
        </div>
        <div>
          <p class="label mb-1">OLT</p>
          <p class="text-xs text-surface-300">{display(ficha.olt ?? ficha.nodo)}</p>
        </div>
        <div>
          <p class="label mb-1">PON</p>
          <p class="font-mono text-xs text-surface-300">{display(ficha.pon_port ?? ficha.puerto_pon)}</p>
        </div>
        <div>
          <p class="label mb-1">Rx / Tx (dBm)</p>
          <p class="font-mono text-xs text-surface-300">
            <span class={Number(ficha.rx_power) < -28 ? 'text-crit' : ''}>{num(ficha.rx_power, 3)}</span>
            <span class="mx-1 text-surface-500">/</span>
            {num(ficha.tx_power, 3)}
          </p>
        </div>
      </div>

      {#if ficha.ultima_medicion}
        <p class="mt-2 text-[10px] text-surface-500">Última medición: {stamp(ficha.ultima_medicion)}</p>
      {/if}
    {/if}

    <div class="mt-4 border-t border-surface-700 pt-4">
      <div class="mb-2 flex items-center justify-between">
        <h4 class="label">Histórico 30 días</h4>
        {#if detailLoading}<span class="text-[10px] text-surface-500">Cargando…</span>{/if}
      </div>
      {#if detail.historico_30d?.muestras_total}
        {@const history = detail.historico_30d}
        <div class="grid grid-cols-4 gap-2 text-center">
          <div class="rounded-lg bg-surface-800 p-2">
            <p class="tabular text-lg font-bold text-surface-200">{display(history.muestras_offline)}</p>
            <p class="text-[10px] text-surface-500">Muestras caídas</p>
          </div>
          <div class="rounded-lg bg-surface-800 p-2">
            <p class="tabular text-lg font-bold text-surface-200">{display(history.dias_offline)}</p>
            <p class="text-[10px] text-surface-500">Días con caída</p>
          </div>
          <div class="rounded-lg bg-surface-800 p-2">
            <p class="tabular text-lg font-bold {Number(history.porcentaje_offline) > 5 ? 'text-crit' : 'text-surface-200'}">{display(history.porcentaje_offline)}%</p>
            <p class="text-[10px] text-surface-500">% fuera de línea</p>
          </div>
          <div class="rounded-lg bg-surface-800 p-2">
            <p class="tabular text-lg font-bold text-surface-200">{display(history.muestras_total)}</p>
            <p class="text-[10px] text-surface-500">Muestras totales</p>
          </div>
        </div>
        <div class="mt-3 flex h-10 items-end gap-[2px]" title={`${history.muestras_total} muestras horarias`}>
          {#each historyBars() as bar}
            <span class="flex-1 rounded-sm {bar.down ? 'bg-crit/80' : 'bg-ok/40'} {bar.height}"></span>
          {/each}
        </div>
        <div class="mt-3 grid gap-2 text-xs text-surface-500 sm:grid-cols-2">
          {#if history.primera_caida}<div>Primera caída: {stamp(history.primera_caida)}</div>{/if}
          {#if history.ultimo_down}<div class="text-right">Última caída: {stamp(history.ultimo_down)}</div>{/if}
          {#if !history.muestras_offline}<div class="text-ok sm:col-span-2">Sin caídas registradas en la ventana.</div>{/if}
        </div>
      {:else if !detailLoading}
        <p class="text-xs text-surface-500">Sin datos de histórico para este cliente.</p>
      {/if}
    </div>

    {#if detail.ficha?.olt && detail.ficha?.serial_onu}
      <div class="mt-4 border-t border-surface-700 pt-4">
        <OpticalPowerHistory
          oltName={String(detail.ficha.olt)}
          onuSerial={String(detail.ficha.serial_onu)}
          title="Potencia óptica del cliente"
        />
      </div>
    {/if}

    <div class="mt-4 border-t border-surface-700 pt-4">
      <h4 class="label mb-2">Infraestructura</h4>
      {#if detail.infraestructura?.length}
        <div class="space-y-2">
          {#each detail.infraestructura as infra}
            <div class="rounded-lg bg-surface-800 p-2">
              <div class="flex items-center justify-between gap-2">
                <div>
                  <p class="text-sm text-surface-200">{display(infra.name)}</p>
                  <p class="font-mono text-[10px] text-surface-500">
                    {display(infra.ip)}{#if infra.type}<span> · {display(infra.type)}</span>{/if}
                  </p>
                </div>
                <span class="rounded-full border px-1.5 py-0.5 text-[10px] font-semibold {infraClass(infra.estado_ping)}">
                  {infra.estado_ping === 'up' ? 'Alcanzable' : infra.estado_ping === 'down' ? 'Sin respuesta' : 'N/D'}
                </span>
              </div>
              {#if infra.latencia_ms !== undefined || infra.perdida_pct !== undefined || infra.downtime_s !== undefined}
                <div class="mt-1.5 flex flex-wrap gap-x-3 border-t border-surface-700 pt-1.5 font-mono text-[10px] text-surface-400">
                  {#if infra.latencia_ms !== undefined}
                    <span>lat {num(infra.latencia_ms, 1)} ms{#if infra.latencia_max_ms !== undefined} (max {num(infra.latencia_max_ms, 1)}){/if}</span>
                  {/if}
                  {#if infra.perdida_pct !== undefined}
                    <span class={Number(infra.perdida_pct) > 0 ? 'text-warn' : ''}>loss {num(infra.perdida_pct, 1)}%</span>
                  {/if}
                  {#if infra.downtime_s !== undefined}
                    <span class={Number(infra.downtime_s) > 0 ? 'text-crit' : ''}>down {num(infra.downtime_s)}s</span>
                  {/if}
                </div>
              {/if}
            </div>
          {/each}
        </div>
      {:else if !detailLoading}
        <p class="text-xs text-surface-500">Sin entidades de infraestructura asociadas.</p>
      {/if}
    </div>
  </div>
{/if}
