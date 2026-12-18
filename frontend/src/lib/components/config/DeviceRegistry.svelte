<script lang="ts">
  import { dashboardConfig } from '$lib/stores/config';
  import StatusPill from '../ui/StatusPill.svelte';

  $: devices = [...$dashboardConfig.devices].sort((a, b) => a.name.localeCompare(b.name));
</script>

<div class="overflow-x-auto">
  <table class="w-full min-w-[640px] border-collapse text-sm">
    <thead>
      <tr class="border-b border-surface-700 text-left text-[11px] uppercase tracking-wider text-surface-400">
        <th class="px-2 py-2">Equipo</th>
        <th class="px-2 py-2">IP</th>
        <th class="px-2 py-2">Tipo</th>
        <th class="px-2 py-2">Nodo</th>
        <th class="px-2 py-2">Estado</th>
        <th class="px-2 py-2">Origen</th>
        <th class="px-2 py-2">Detectado</th>
      </tr>
    </thead>
    <tbody>
      {#each devices as device (device.id)}
        <tr class="border-b border-surface-800/70 last:border-0">
          <td class="px-2 py-2 font-medium text-surface-200">{device.name}</td>
          <td class="px-2 py-2 font-mono text-xs text-surface-400">{device.ip ?? '—'}</td>
          <td class="px-2 py-2 text-surface-400">{device.kind}</td>
          <td class="px-2 py-2 text-surface-400">{device.node ?? '—'}</td>
          <td class="px-2 py-2"><StatusPill status={device.status} /></td>
          <td class="px-2 py-2">
            <span class="rounded bg-surface-800 px-1.5 py-0.5 text-[10px] uppercase text-surface-400">{device.source}</span>
          </td>
          <td class="px-2 py-2 text-xs text-surface-500">{new Date(device.discoveredAt).toLocaleDateString()}</td>
        </tr>
      {/each}
    </tbody>
  </table>
</div>
