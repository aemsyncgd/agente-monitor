<script lang="ts">
  import { onMount } from 'svelte';
  import {
    fetchReporteConfig,
    fetchReporteDiscover,
    fetchReporteStatus,
    generateReporteNow,
    saveReporteConfig,
    triggerReporteAlerts
  } from '$lib/api/reporte';
  import { toast } from '$lib/stores/ui';
  import type {
    ReporteConfig,
    ReporteDiscovered,
    ReporteInterfaceConfig,
    ReporteOltConfig,
    ReporteStatus
  } from '$lib/types';

  let config: ReporteConfig = { enabled: true, schedules: [], mikrotiks: [], olts: [] };
  let status: ReporteStatus | null = null;
  let discovered: ReporteDiscovered = { mikrotiks: [], olts: [] };
  let loading = true;
  let busy: 'status' | 'save' | 'generate' | 'alerts' | null = null;
  let syncing = false;
  let result = '';
  let resultError = false;
  let newMikrotikName = '';
  let newMikrotikFromDiscover = '';
  let newOltName = '';
  let newOltFromDiscover = '';

  $: blocked = busy !== null || syncing;
  $: availableMikrotiks = discovered.mikrotiks.filter(
    (host) => !config.mikrotiks.some((existing) => existing.name === host.name)
  );
  $: availableOlts = discovered.olts.filter(
    (host) => !config.olts.some((existing) => existing.name === host.name)
  );

  function message(error: unknown): string {
    return (error instanceof Error ? error.message : String(error)).slice(0, 180);
  }

  function fail(prefix: string, error: unknown): void {
    result = `${prefix}: ${message(error)}`;
    resultError = true;
    toast(result, 'error');
  }

  onMount(() => {
    void (async () => {
      const [loadedConfig, loadedStatus] = await Promise.allSettled([
        fetchReporteConfig(),
        fetchReporteStatus()
      ]);
      if (loadedConfig.status === 'fulfilled') config = loadedConfig.value;
      else fail('No se pudo cargar la configuración del reporte', loadedConfig.reason);
      if (loadedStatus.status === 'fulfilled') status = loadedStatus.value;
      loading = false;
      await syncHosts(true);
    })();
  });

  async function syncHosts(silent: boolean): Promise<void> {
    syncing = true;
    try {
      discovered = await fetchReporteDiscover();
      if (!silent) {
        toast(
          `Descubiertos ${discovered.mikrotiks.length} MikroTiks y ${discovered.olts.length} OLTs`,
          discovered.error ? 'error' : 'success'
        );
        if (discovered.error) {
          result = `Descubrimiento parcial: ${discovered.error}`;
          resultError = true;
        }
      }
    } catch (error) {
      if (!silent) fail('No se pudieron sincronizar los hosts', error);
    } finally {
      syncing = false;
    }
  }

  async function refreshStatus(): Promise<void> {
    if (blocked) return;
    busy = 'status';
    result = '';
    try {
      const [current, hosts] = await Promise.all([fetchReporteStatus(), fetchReporteDiscover()]);
      status = current;
      discovered = hosts;
      result = current.status === 'active' ? 'Reporte automático activo' : 'Reporte automático pausado';
      result += `. ${current.mikrotiks_configured} MikroTiks, ${current.olts_configured} OLTs, ${current.analyzed_interfaces} interfaces con gráfico histórico.`;
      resultError = Boolean(hosts.error);
      if (hosts.error) result += ` Descubrimiento: ${hosts.error}`;
      toast('Estado del reporte actualizado', 'success');
    } catch (error) {
      fail('No se pudo consultar el estado del reporte', error);
    } finally {
      busy = null;
    }
  }

  async function save(): Promise<void> {
    if (blocked) return;
    busy = 'save';
    result = '';
    try {
      config = await saveReporteConfig(config);
      status = await fetchReporteStatus();
      result = config.enabled
        ? 'Configuración guardada y reporte automático activo.'
        : 'Configuración guardada; reporte automático pausado.';
      resultError = false;
      toast(result, 'success');
    } catch (error) {
      fail('No se pudo guardar la configuración', error);
    } finally {
      busy = null;
    }
  }

  async function toggleEnabled(): Promise<void> {
    if (blocked) return;
    config = { ...config, enabled: !config.enabled };
    await save();
  }

  async function generate(): Promise<void> {
    if (blocked) return;
    busy = 'generate';
    result = '';
    resultError = false;
    try {
      // Igual que en el dashboard clásico: se guarda primero lo que está en pantalla.
      config = await saveReporteConfig(config);
      result = await generateReporteNow();
      toast('Reporte enviado a Telegram', 'success');
      status = await fetchReporteStatus();
    } catch (error) {
      fail('No se pudo generar el reporte', error);
    } finally {
      busy = null;
    }
  }

  async function runAlerts(): Promise<void> {
    if (blocked) return;
    busy = 'alerts';
    result = '';
    try {
      result = await triggerReporteAlerts();
      resultError = false;
      toast('Revisión de alertas ejecutada', 'success');
    } catch (error) {
      fail('No se pudo ejecutar la revisión de alertas', error);
    } finally {
      busy = null;
    }
  }

  function addSchedule(): void {
    config = { ...config, schedules: [...config.schedules, '12:00'] };
  }

  function setSchedule(index: number, value: string): void {
    config = {
      ...config,
      schedules: config.schedules.map((slot, i) => (i === index ? value : slot))
    };
  }

  function removeSchedule(index: number): void {
    config = { ...config, schedules: config.schedules.filter((_, i) => i !== index) };
  }

  function discoveredMkInterfaces(name: string): string[] {
    return discovered.mikrotiks.find((host) => host.name === name)?.interfaces ?? [];
  }

  function discoveredOltGeInterfaces(name: string): string[] {
    return discovered.olts.find((host) => host.name === name)?.ge_interfaces ?? [];
  }

  function addMikrotik(): void {
    const name = (newMikrotikFromDiscover || newMikrotikName).trim();
    if (!name || config.mikrotiks.some((host) => host.name === name)) return;
    const source = discovered.mikrotiks.find((host) => host.name === name);
    const interfaces: ReporteInterfaceConfig[] = source
      ? source.interfaces
          .filter((iface) => !/^(pppoe-|lo|bridge|lte|wlan|vlan)/.test(iface))
          .slice(0, 10)
          .map((iface) => ({ name: iface, analyze: false }))
      : [];
    config = { ...config, mikrotiks: [...config.mikrotiks, { name, interfaces }] };
    newMikrotikName = '';
    newMikrotikFromDiscover = '';
  }

  function removeMikrotik(index: number): void {
    config = { ...config, mikrotiks: config.mikrotiks.filter((_, i) => i !== index) };
  }

  function addMkInterface(index: number, name: string): void {
    const host = config.mikrotiks[index];
    if (!host || host.interfaces.some((iface) => iface.name === name)) return;
    config = {
      ...config,
      mikrotiks: config.mikrotiks.map((item, i) =>
        i === index
          ? { ...item, interfaces: [...item.interfaces, { name, analyze: false }] }
          : item
      )
    };
  }

  function removeMkInterface(hostIndex: number, ifaceIndex: number): void {
    config = {
      ...config,
      mikrotiks: config.mikrotiks.map((host, i) =>
        i === hostIndex
          ? { ...host, interfaces: host.interfaces.filter((_, j) => j !== ifaceIndex) }
          : host
      )
    };
  }

  function setMkAnalyze(hostIndex: number, ifaceIndex: number, analyze: boolean): void {
    config = {
      ...config,
      mikrotiks: config.mikrotiks.map((host, i) =>
        i === hostIndex
          ? {
              ...host,
              interfaces: host.interfaces.map((iface, j) => (j === ifaceIndex ? { ...iface, analyze } : iface))
            }
          : host
      )
    };
  }

  function addOlt(): void {
    const name = (newOltFromDiscover || newOltName).trim();
    if (!name || config.olts.some((host) => host.name === name)) return;
    const source = discovered.olts.find((host) => host.name === name);
    const ge_interfaces: ReporteInterfaceConfig[] = source
      ? source.ge_interfaces.map((iface) => ({ name: iface, analyze: false }))
      : [];
    config = { ...config, olts: [...config.olts, { name, ge_interfaces, pon_monitoring: true }] };
    newOltName = '';
    newOltFromDiscover = '';
  }

  function removeOlt(index: number): void {
    config = { ...config, olts: config.olts.filter((_, i) => i !== index) };
  }

  function setOltPon(index: number, pon_monitoring: boolean): void {
    config = {
      ...config,
      olts: config.olts.map((host, i) => (i === index ? { ...host, pon_monitoring } : host))
    };
  }

  function addOltGeInterface(index: number, name: string): void {
    const host: ReporteOltConfig | undefined = config.olts[index];
    if (!host || host.ge_interfaces.some((iface) => iface.name === name)) return;
    config = {
      ...config,
      olts: config.olts.map((item, i) =>
        i === index
          ? { ...item, ge_interfaces: [...item.ge_interfaces, { name, analyze: false }] }
          : item
      )
    };
  }

  function removeOltGeInterface(hostIndex: number, ifaceIndex: number): void {
    config = {
      ...config,
      olts: config.olts.map((host, i) =>
        i === hostIndex
          ? { ...host, ge_interfaces: host.ge_interfaces.filter((_, j) => j !== ifaceIndex) }
          : host
      )
    };
  }

  function setOltAnalyze(hostIndex: number, ifaceIndex: number, analyze: boolean): void {
    config = {
      ...config,
      olts: config.olts.map((host, i) =>
        i === hostIndex
          ? {
              ...host,
              ge_interfaces: host.ge_interfaces.map((iface, j) =>
                j === ifaceIndex ? { ...iface, analyze } : iface
              )
            }
          : host
      )
    };
  }
</script>

<div class="space-y-5 text-sm">
  {#if loading}
    <p class="text-xs text-surface-400">Cargando configuración del reporte…</p>
  {/if}

  <div class="space-y-3 rounded-lg border border-surface-700/60 bg-surface-850/60 p-3">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2">
        <span
          class="h-2.5 w-2.5 rounded-full {status?.status === 'active' ? 'bg-emerald-500' : 'bg-amber-500'}"
        ></span>
        <span class="text-xs text-surface-300">
          Reporte automático: {status ? (status.status === 'active' ? 'activo' : 'pausado') : 'sin consultar'}
        </span>
      </div>
      <label class="flex cursor-pointer items-center gap-2 text-xs text-surface-300">
        <input
          type="checkbox"
          class="h-3.5 w-3.5 accent-emerald-500"
          checked={config.enabled}
          disabled={blocked}
          on:change={() => void toggleEnabled()}
        />
        Habilitado
      </label>
    </div>

    <div class="flex flex-wrap gap-2">
      <button class="btn text-xs" disabled={blocked} on:click={() => void refreshStatus()}>
        {busy === 'status' ? 'Consultando…' : 'Verificar estado'}
      </button>
      <button class="btn text-xs" disabled={blocked} on:click={() => void save()}>
        {busy === 'save' ? 'Guardando…' : 'Guardar y activar'}
      </button>
      <button class="btn btn-primary text-xs" disabled={blocked} on:click={() => void generate()}>
        {busy === 'generate' ? 'Generando reporte… (puede tardar varios minutos)' : 'Generar reporte ahora'}
      </button>
    </div>

    {#if result}
      <p class="text-xs {resultError ? 'text-crit' : 'text-ok'}">{result}</p>
    {/if}

    <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-surface-500">
      <span>MikroTiks: {status?.mikrotiks_configured ?? 0}</span>
      <span>OLTs: {status?.olts_configured ?? 0}</span>
      <span>Con gráfico histórico: {status?.analyzed_interfaces ?? 0}</span>
      <button
        class="text-info hover:underline disabled:opacity-50 disabled:no-underline"
        disabled={blocked}
        on:click={() => void runAlerts()}
      >
        {busy === 'alerts' ? 'Ejecutando…' : 'Revisar alertas ahora'}
      </button>
    </div>

    <p class="text-[11px] leading-relaxed text-surface-500">
      Marca una interfaz para incluir su gráfico histórico en el reporte (ventana no-monitoreo 21:00–08:00).
      Leyenda PON: &lt;6 🟢 &lt;9 🟡 &lt;13 🟠 ≥13 🔴
    </p>
  </div>

  <section class="space-y-2">
    <h4 class="label">Horarios de envío</h4>
    <div class="flex flex-wrap gap-2">
      {#each config.schedules as slot, index (index)}
        <div class="flex items-center gap-1 rounded-lg border border-surface-700 bg-surface-800 px-2 py-1">
          <input
            class="w-20 bg-transparent font-mono text-xs text-surface-200 outline-none"
            type="time"
            value={slot}
            on:change={(event) => setSchedule(index, event.currentTarget.value)}
          />
          <button class="text-xs text-crit hover:text-red-300" aria-label="Quitar horario" on:click={() => removeSchedule(index)}>
            ×
          </button>
        </div>
      {/each}
      <button
        class="rounded-lg border border-dashed border-surface-600 px-3 py-1.5 text-xs text-info hover:border-info/60"
        on:click={addSchedule}
      >
        + Añadir horario
      </button>
    </div>
  </section>

  <section class="space-y-2">
    <div class="flex items-center justify-between gap-3">
      <h4 class="label">MikroTiks incluidos en el reporte</h4>
      <button
        class="text-[11px] text-info hover:underline disabled:opacity-50"
        disabled={blocked}
        on:click={() => void syncHosts(false)}
      >
        {syncing ? 'Sincronizando…' : 'Sincronizar hosts'}
      </button>
    </div>

    {#each config.mikrotiks as host, hostIndex (host.name)}
      <div class="space-y-2 rounded-lg border border-surface-700/60 bg-surface-800/50 p-3">
        <div class="flex items-center justify-between gap-2">
          <span class="truncate text-xs font-medium text-surface-200">{host.name}</span>
          <button class="text-xs text-crit hover:underline" on:click={() => removeMikrotik(hostIndex)}>Quitar</button>
        </div>
        <div class="flex flex-wrap items-center gap-1.5">
          {#each host.interfaces as iface, ifaceIndex (iface.name)}
            <span
              class="inline-flex items-center gap-1 rounded-full bg-surface-700 px-2 py-0.5 text-[11px] text-surface-300"
              title={iface.analyze ? 'Incluida en el gráfico histórico' : 'Marcar para generar su gráfico histórico'}
            >
              <input
                type="checkbox"
                class="h-3 w-3 accent-emerald-500"
                checked={iface.analyze}
                on:change={(event) => setMkAnalyze(hostIndex, ifaceIndex, event.currentTarget.checked)}
              />
              {iface.name}
              <button
                class="text-surface-500 hover:text-crit"
                aria-label={`Quitar interfaz ${iface.name}`}
                on:click={() => removeMkInterface(hostIndex, ifaceIndex)}
              >
                ×
              </button>
            </span>
          {/each}
          <select
            class="rounded-full border border-surface-600 bg-surface-700 px-2 py-0.5 text-[11px] text-surface-300 outline-none"
            on:change={(event) => {
              const value = event.currentTarget.value;
              event.currentTarget.value = '';
              if (value) addMkInterface(hostIndex, value);
            }}
          >
            <option value="">+ interfaz</option>
            {#each discoveredMkInterfaces(host.name) as name (name)}
              <option value={name} disabled={host.interfaces.some((item) => item.name === name)}>{name}</option>
            {/each}
          </select>
        </div>
      </div>
    {:else}
      <p class="text-xs text-surface-500">No hay MikroTiks configurados en el reporte.</p>
    {/each}

    <div class="flex flex-wrap gap-2">
      <input
        class="input flex-1 text-xs"
        placeholder="Nombre del MikroTik"
        bind:value={newMikrotikName}
      />
      <select class="input w-auto text-xs" bind:value={newMikrotikFromDiscover}>
        <option value="">o desde InfluxDB…</option>
        {#each availableMikrotiks as host (host.name)}
          <option value={host.name}>{host.name}</option>
        {/each}
      </select>
      <button
        class="btn text-xs"
        disabled={!newMikrotikName && !newMikrotikFromDiscover}
        on:click={addMikrotik}
      >
        + Agregar
      </button>
    </div>
  </section>

  <section class="space-y-2">
    <h4 class="label">OLTs incluidas en el reporte</h4>

    {#each config.olts as host, hostIndex (host.name)}
      <div class="space-y-2 rounded-lg border border-surface-700/60 bg-surface-800/50 p-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <span class="truncate text-xs font-medium text-surface-200">{host.name}</span>
          <div class="flex items-center gap-3">
            <label class="flex cursor-pointer items-center gap-1.5 text-[11px] text-surface-400">
              <input
                type="checkbox"
                class="h-3 w-3 accent-emerald-500"
                checked={host.pon_monitoring}
                on:change={(event) => setOltPon(hostIndex, event.currentTarget.checked)}
              />
              Monitorear PON
            </label>
            <button class="text-xs text-crit hover:underline" on:click={() => removeOlt(hostIndex)}>Quitar</button>
          </div>
        </div>
        <div>
          <p class="mb-1 text-[11px] text-surface-500">Interfaces GE (uplink):</p>
          <div class="flex flex-wrap items-center gap-1.5">
            {#each host.ge_interfaces as iface, ifaceIndex (iface.name)}
              <span
                class="inline-flex items-center gap-1 rounded-full bg-surface-700 px-2 py-0.5 text-[11px] text-surface-300"
                title={iface.analyze ? 'Incluida en el gráfico histórico' : 'Marcar para generar su gráfico histórico'}
              >
                <input
                  type="checkbox"
                  class="h-3 w-3 accent-emerald-500"
                  checked={iface.analyze}
                  on:change={(event) => setOltAnalyze(hostIndex, ifaceIndex, event.currentTarget.checked)}
                />
                {iface.name}
                <button
                  class="text-surface-500 hover:text-crit"
                  aria-label={`Quitar interfaz ${iface.name}`}
                  on:click={() => removeOltGeInterface(hostIndex, ifaceIndex)}
                >
                  ×
                </button>
              </span>
            {/each}
            <select
              class="rounded-full border border-surface-600 bg-surface-700 px-2 py-0.5 text-[11px] text-surface-300 outline-none"
              on:change={(event) => {
                const value = event.currentTarget.value;
                event.currentTarget.value = '';
                if (value) addOltGeInterface(hostIndex, value);
              }}
            >
              <option value="">+ GE</option>
              {#each discoveredOltGeInterfaces(host.name) as name (name)}
                <option value={name} disabled={host.ge_interfaces.some((item) => item.name === name)}>{name}</option>
              {/each}
            </select>
          </div>
        </div>
      </div>
    {:else}
      <p class="text-xs text-surface-500">No hay OLTs configuradas en el reporte.</p>
    {/each}

    <div class="flex flex-wrap gap-2">
      <input class="input flex-1 text-xs" placeholder="Nombre de la OLT" bind:value={newOltName} />
      <select class="input w-auto text-xs" bind:value={newOltFromDiscover}>
        <option value="">o desde InfluxDB…</option>
        {#each availableOlts as host (host.name)}
          <option value={host.name}>{host.name}</option>
        {/each}
      </select>
      <button class="btn text-xs" disabled={!newOltName && !newOltFromDiscover} on:click={addOlt}>
        + Agregar
      </button>
    </div>
  </section>

  <div class="flex justify-end">
    <button class="btn btn-primary text-xs" disabled={blocked} on:click={() => void save()}>
      {busy === 'save' ? 'Guardando…' : 'Guardar configuración'}
    </button>
  </div>
</div>
