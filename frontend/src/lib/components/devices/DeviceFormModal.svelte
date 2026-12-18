<script lang="ts">
  import { onDestroy } from 'svelte';
  import { saveManagedDevice, testDeviceConnection } from '$lib/api/deviceAdmin';
  import { toast } from '$lib/stores/ui';
  import type {
    ManagedDevice,
    ManagedKind,
    MikrotikFormValues,
    NodeInfo,
    OltFormValues
  } from '$lib/types';

  export let kind: ManagedKind;
  export let device: ManagedDevice | null = null;
  export let nodes: NodeInfo[] = [];
  export let onClose: () => void = () => {};
  export let onSaved: () => void = () => {};

  interface FormState {
    node: string;
    ip: string;
    hostname: string;
    community: string;
    snmp_port: number;
    conectado_a: string;
    role: string;
    modelo: string;
    pon_count: number;
    descripcion: string;
  }

  const IPV4 = /^(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(\.(25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}$/;
  const ROLES = ['principal', 'distribucion', 'secundario', 'respaldo'];
  const MODELOS_OLT = ['V1600G0B', 'V1600G1', 'V1600G2B'];

  function initial(): FormState {
    if (device) {
      return {
        node: device.node ?? '',
        ip: device.ip ?? '',
        hostname: device.hostname ?? '',
        community: device.community ?? '',
        snmp_port: device.snmp_port ?? 161,
        conectado_a: device.conectado_a ?? '',
        role: device.role ?? 'principal',
        modelo: device.modelo ?? '',
        pon_count: device.pon_count ?? 8,
        descripcion: device.descripcion ?? ''
      };
    }
    return {
      node: nodes[0]?.name ?? '',
      ip: '',
      hostname: '',
      community: '',
      snmp_port: 161,
      conectado_a: '',
      role: 'principal',
      modelo: kind === 'olt' ? 'V1600G1' : '',
      pon_count: 8,
      descripcion: ''
    };
  }

  let form: FormState = initial();
  let testLogs: string[] = [];
  let testing = false;
  let saving = false;
  let controller: AbortController | null = null;

  $: ipValid = IPV4.test(form.ip.trim());
  $: currentNode = device && form.node && !nodes.some((item) => item.name === form.node)
    ? {
        name: form.node,
        description: 'Nodo actual',
        status: 'unknown' as const,
        intervalSeconds: 60,
        mikrotikCount: 0,
        oltCount: 0,
        olts: []
      }
    : null;
  $: nodeOptions = currentNode ? [currentNode, ...nodes] : nodes;

  onDestroy(() => controller?.abort());

  function logClass(line: string): string {
    if (/STATUS OK|\[OK\]/.test(line)) return 'text-emerald-300';
    if (/STATUS PARCIAL|\[WARN\]/.test(line)) return 'text-amber-300';
    if (/STATUS ERROR|\[FAIL\]/.test(line)) return 'text-rose-300';
    return 'text-surface-400';
  }

  async function runTest(): Promise<void> {
    if (!ipValid) {
      toast('La IP debe ser una dirección IPv4 válida.', 'error');
      return;
    }
    controller?.abort();
    controller = new AbortController();
    testLogs = [];
    testing = true;
    try {
      const result = await testDeviceConnection(kind, form as MikrotikFormValues | OltFormValues, controller.signal);
      testLogs = result.logs?.length ? result.logs : [result.success ? 'STATUS OK' : 'STATUS ERROR'];
      toast(result.success ? 'Prueba de conexión correcta' : 'Prueba de conexión con problemas', result.success ? 'success' : 'error');
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return;
      testLogs = [`[FAIL] ${error instanceof Error ? error.message : String(error)}`, 'STATUS ERROR'];
      toast('No se pudo probar la conexión', 'error');
    } finally {
      testing = false;
      controller = null;
    }
  }

  async function save(): Promise<void> {
    if (!ipValid || !form.hostname.trim() || !form.node) {
      toast('Complete IP, hostname y nodo antes de guardar.', 'error');
      return;
    }
    saving = true;
    try {
      await saveManagedDevice(kind, form as MikrotikFormValues | OltFormValues, device?.ip ?? '');
      toast(device ? 'Equipo actualizado' : 'Equipo creado', 'success');
      onSaved();
    } catch (error) {
      toast(`No se pudo guardar: ${error instanceof Error ? error.message : String(error)}`, 'error');
    } finally {
      saving = false;
    }
  }
</script>

<div class="fixed inset-0 z-50 flex items-center justify-center p-4" role="presentation">
  <button
    type="button"
    class="absolute inset-0 cursor-default bg-black/70 backdrop-blur-sm"
    aria-label="Cerrar formulario"
    on:click={onClose}
  ></button>
  <form
    class="relative flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-white/10 bg-[#0b1120] shadow-2xl"
    on:submit|preventDefault={save}
  >
    <header class="flex shrink-0 items-center justify-between gap-4 border-b border-white/10 px-5 py-4">
      <div>
        <h2 class="text-base font-semibold text-white">
          {device ? 'Editar' : 'Nuevo'} {kind === 'olt' ? 'OLT' : 'MikroTik'}
        </h2>
        <p class="text-xs text-surface-400">Campos del menú Dispositivos del dashboard clásico.</p>
      </div>
      <button
        type="button"
        class="shrink-0 rounded-lg border border-white/10 px-2.5 py-1 text-xs text-surface-400 transition hover:bg-white/10 hover:text-white"
        on:click={onClose}
        aria-label="Cerrar"
      >✕</button>
    </header>

    <div class="min-h-0 flex-1 space-y-4 overflow-y-auto px-5 py-4">
      <div class="grid gap-3 sm:grid-cols-2">
        <label class="block">
          <span class="label">Nodo</span>
          <select
            class="input mt-1"
            bind:value={form.node}
            disabled={Boolean(device)}
            required
          >
            {#each nodeOptions as node (node.name)}
              <option value={node.name}>{node.name}</option>
            {/each}
          </select>
        </label>
        <label class="block">
          <span class="label">Dirección IP</span>
          <input
            class="input mt-1 font-mono"
            bind:value={form.ip}
            disabled={Boolean(device)}
            placeholder="10.0.0.1"
            aria-invalid={!ipValid}
            required
          />
          {#if !ipValid && form.ip}
            <span class="mt-1 block text-xs text-rose-300">Debe ser una IPv4 válida.</span>
          {/if}
        </label>
        <label class="block">
          <span class="label">Hostname</span>
          <input class="input mt-1" bind:value={form.hostname} placeholder="RB5009-CORE" required />
        </label>
        <label class="block">
          <span class="label">Conectado a (IP o hostname)</span>
          <input
            class="input mt-1"
            bind:value={form.conectado_a}
            placeholder="__core__ o 10.0.0.1"
          />
        </label>
        <label class="block">
          <span class="label">Community SNMP</span>
          <input class="input mt-1" bind:value={form.community} placeholder="public (si se deja vacío)" />
        </label>
        <label class="block">
          <span class="label">Puerto SNMP</span>
          <input
            class="input mt-1 font-mono"
            type="number"
            min="1"
            max="65535"
            bind:value={form.snmp_port}
            placeholder="161"
          />
          <span class="mt-1 block text-xs text-surface-400">UDP del agente SNMP (161 por defecto).</span>
        </label>
        {#if kind === 'mikrotik'}
          <label class="block">
            <span class="label">Rol</span>
            <select class="input mt-1" bind:value={form.role}>
              {#each ROLES as role}<option value={role}>{role}</option>{/each}
            </select>
          </label>
          <label class="block sm:col-span-2">
            <span class="label">Modelo</span>
            <input class="input mt-1" bind:value={form.modelo} placeholder="RB5009" />
          </label>
        {:else}
          <label class="block">
            <span class="label">Modelo</span>
            <select class="input mt-1" bind:value={form.modelo}>
              {#each MODELOS_OLT as modelo}<option value={modelo}>{modelo}</option>{/each}
            </select>
          </label>
          <label class="block">
            <span class="label">Cantidad de PON</span>
            <input
              class="input mt-1"
              type="number"
              min="1"
              max="32"
              bind:value={form.pon_count}
              required
            />
          </label>
          <label class="block sm:col-span-2">
            <span class="label">Descripción</span>
            <input class="input mt-1" bind:value={form.descripcion} placeholder="Sector norte" />
          </label>
        {/if}
      </div>

      <div class="rounded-lg border border-surface-700/70 bg-surface-850/60 p-3">
        <div class="flex items-center justify-between gap-2">
          <span class="label">Prueba de conexión</span>
          <button type="button" class="btn !py-1 !text-xs" on:click={runTest} disabled={testing || !ipValid}>
            {testing ? 'Probando…' : 'Test'}
          </button>
        </div>
        {#if testLogs.length}
          <ul class="mt-2 space-y-0.5 font-mono text-[11px]">
            {#each testLogs as line, index}
              <li class={logClass(line)}>{line}</li>
            {/each}
          </ul>
          <p class="mt-2 text-[10px] text-surface-500">
            STATUS OK · STATUS PARCIAL · STATUS ERROR según el resultado del SNMP.
          </p>
        {:else}
          <p class="mt-2 text-xs text-surface-500">
            Si la community está vacía se prueba y guarda con <span class="font-mono">public</span>.
          </p>
        {/if}
      </div>
    </div>

    <footer class="flex shrink-0 justify-end gap-2 border-t border-white/10 px-5 py-3">
      <button type="button" class="btn" on:click={onClose}>Cancelar</button>
      <button type="submit" class="btn btn-primary" disabled={saving}>
        {saving ? 'Guardando…' : 'Guardar'}
      </button>
    </footer>
  </form>
</div>
