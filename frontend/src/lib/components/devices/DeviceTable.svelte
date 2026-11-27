<script lang="ts">
  import EmptyState from '../ui/EmptyState.svelte';
  import { resolveDeviceStatus } from '$lib/devices/topology';
  import type { ManagedDevice } from '$lib/types';

  export let devices: ManagedDevice[] = [];
  export let onEdit: (device: ManagedDevice) => void = () => {};
  export let onDelete: (device: ManagedDevice) => void = () => {};

  const statusStyle: Record<string, string> = {
    online: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300',
    ping: 'border-amber-500/30 bg-amber-500/10 text-amber-300',
    down: 'border-rose-500/30 bg-rose-500/10 text-rose-300'
  };
  const statusLabel: Record<string, string> = {
    online: 'Online',
    ping: 'Ping OK',
    down: 'Caído'
  };

  function status(device: ManagedDevice): string {
    return resolveDeviceStatus(device, device.pingOk);
  }

  function detail(device: ManagedDevice): string {
    if (device.kind === 'olt') {
      const pon = device.pon_count != null ? ` · ${device.pon_count} PON` : '';
      return `${device.modelo || 'OLT'}${pon}`;
    }
    return [device.role, device.modelo].filter(Boolean).join(' · ') || '—';
  }
</script>

<div class="panel min-w-0 overflow-hidden">
  <div class="overflow-x-auto">
    <table class="w-full min-w-[860px] text-left text-sm">
      <thead>
        <tr class="border-b border-surface-700/60 text-[10px] uppercase tracking-wider text-surface-400">
          <th class="px-3 py-2 font-medium">Tipo</th>
          <th class="px-3 py-2 font-medium">Hostname</th>
          <th class="px-3 py-2 font-medium">IP</th>
          <th class="px-3 py-2 font-medium">Nodo</th>
          <th class="px-3 py-2 font-medium">Detalles</th>
          <th class="px-3 py-2 font-medium">Estado</th>
          <th class="px-3 py-2 text-right font-medium">Acciones</th>
        </tr>
      </thead>
      <tbody>
        {#each devices as device (device.kind + ':' + device.ip)}
          {@const current = status(device)}
          <tr class="border-b border-surface-800/70 transition hover:bg-white/[0.02]">
            <td class="px-3 py-2">
              <span
                class="rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase {device.kind === 'olt'
                  ? 'bg-amber-500/10 text-amber-300'
                  : 'bg-emerald-500/10 text-emerald-300'}"
              >
                {device.kind}
              </span>
            </td>
            <td class="px-3 py-2 font-medium text-surface-100">{device.hostname || '—'}</td>
            <td class="px-3 py-2 font-mono text-xs text-surface-300">{device.ip || '—'}</td>
            <td class="px-3 py-2 text-surface-300">{device.node || '—'}</td>
            <td class="px-3 py-2 text-xs text-surface-400">
              <span>{detail(device)}</span>
              {#if device.conectado_a}
                <span class="ml-1 text-info/80">→ {device.conectado_a}</span>
              {/if}
            </td>
            <td class="px-3 py-2">
              <span class="rounded border px-2 py-0.5 text-[11px] font-semibold {statusStyle[current]}">
                {statusLabel[current]}
              </span>
            </td>
            <td class="px-3 py-2">
              <div class="flex justify-end gap-1">
                <button type="button" class="btn !px-2 !py-1 !text-xs" on:click={() => onEdit(device)}>
                  Editar
                </button>
                <button
                  type="button"
                  class="btn btn-danger !px-2 !py-1 !text-xs"
                  on:click={() => onDelete(device)}
                >
                  Eliminar
                </button>
              </div>
            </td>
          </tr>
        {/each}
      </tbody>
    </table>
  </div>
  {#if devices.length === 0}
    <EmptyState
      title="Sin equipos gestionados"
      detail="No hay equipos configurados en el inventario o la búsqueda no devolvió resultados."
    />
  {/if}
</div>
