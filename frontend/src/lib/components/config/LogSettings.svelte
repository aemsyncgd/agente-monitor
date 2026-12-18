<script lang="ts">
  import { dashboardConfig, schedulePersist, updateLogFilters } from '$lib/stores/config';
  import type { LogFilters } from '$lib/types';
  import { LOG_EQUIPMENT_TYPES, LOG_CLIENT_TYPES, DEFAULT_LOG_FILTERS } from '$lib/api/adapters';

  function isEquipmentEnabled(type: string): boolean {
    return $dashboardConfig.logFilters.equipment[type] ?? DEFAULT_LOG_FILTERS.equipment[type] ?? true;
  }

  function isClientEnabled(type: string): boolean {
    return $dashboardConfig.logFilters.clients[type] ?? DEFAULT_LOG_FILTERS.clients[type] ?? true;
  }

  function toggleEquipment(type: string, checked: boolean): void {
    updateLogFilters({ equipment: { [type]: checked } });
    schedulePersist();
  }

  function toggleClient(type: string, checked: boolean): void {
    updateLogFilters({ clients: { [type]: checked } });
    schedulePersist();
  }

  function toggleAll(kind: keyof LogFilters, checked: boolean): void {
    const next: LogFilters = {
      equipment: { ...$dashboardConfig.logFilters.equipment },
      clients: { ...$dashboardConfig.logFilters.clients }
    };
    const list = kind === 'equipment' ? LOG_EQUIPMENT_TYPES : LOG_CLIENT_TYPES;
    for (const type of list) next[kind][type] = checked;
    updateLogFilters(next);
    schedulePersist();
  }
</script>

<div class="space-y-5">
  <div class="rounded-xl border border-surface-700/70 bg-surface-850/50 p-4">
    <div class="flex items-center gap-2 mb-3">
      <span class="font-semibold text-surface-200">Mikrotiks y equipos</span>
      <span class="ml-auto text-[10px] uppercase tracking-wider text-surface-500">syslog de equipos</span>
    </div>
    <p class="text-xs text-surface-500 mb-3">
      Tipos de log de equipos (MikroTik, switch y OLT): interfaces, sistema, PPPoE, firewall, rutas, wireless, etc.
    </p>
    <div class="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
      {#each LOG_EQUIPMENT_TYPES as type}
        <label class="flex items-center gap-2 rounded border border-surface-700/60 bg-surface-900/40 p-2 text-sm text-surface-300 hover:bg-surface-800/60 transition-colors">
          <input
            type="checkbox"
            class="h-4 w-4 accent-blue-500 shrink-0"
            checked={isEquipmentEnabled(type)}
            on:change={(event) => toggleEquipment(type, event.currentTarget.checked)}
          />
          <span>{type}</span>
        </label>
      {/each}
    </div>
    <div class="mt-2 flex items-center gap-2 text-xs text-surface-500">
      <button
        type="button"
        class="underline underline-offset-2 hover:text-surface-200"
        on:click={() => toggleAll('equipment', true)}
      >
        Marcar todos
      </button>
      <button
        type="button"
        class="underline underline-offset-2 hover:text-surface-200"
        on:click={() => toggleAll('equipment', false)}
      >
        Desmarcar todos
      </button>
    </div>
  </div>

  <div class="rounded-xl border border-surface-700/70 bg-surface-850/50 p-4">
    <div class="flex items-center gap-2 mb-3">
      <span class="font-semibold text-surface-200">OLTs (eventos de clientes)</span>
      <span class="ml-auto text-[10px] uppercase tracking-wider text-surface-500">clientes</span>
    </div>
    <p class="text-xs text-surface-500 mb-3">
      Eventos que afectan a clientes de OLT: ONU (LOS, Offline, Dying Gasp, BIP8, registro), sesiones PPPoE y otros.
    </p>
    <div class="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
      {#each LOG_CLIENT_TYPES as type}
        <label class="flex items-center gap-2 rounded border border-surface-700/60 bg-surface-900/40 p-2 text-sm text-surface-300 hover:bg-surface-800/60 transition-colors">
          <input
            type="checkbox"
            class="h-4 w-4 accent-blue-500 shrink-0"
            checked={isClientEnabled(type)}
            on:change={(event) => toggleClient(type, event.currentTarget.checked)}
          />
          <span>{type}</span>
        </label>
      {/each}
    </div>
    <div class="mt-2 flex items-center gap-2 text-xs text-surface-500">
      <button
        type="button"
        class="underline underline-offset-2 hover:text-surface-200"
        on:click={() => toggleAll('clients', true)}
      >
        Marcar todos
      </button>
      <button
        type="button"
        class="underline underline-offset-2 hover:text-surface-200"
        on:click={() => toggleAll('clients', false)}
      >
        Desmarcar todos
      </button>
    </div>
  </div>

  <p class="text-[11px] text-surface-500">
    Los cambios se guardan automáticamente y se aplican al panel Logs: solo se muestran los eventos de los tipos marcados.
  </p>
</div>
