<script lang="ts">
  import { dashboardConfig, schedulePersist, updateThreshold, updateTv } from '$lib/stores/config';
  import type { Thresholds } from '$lib/types';

  const thresholdFields: Array<{ key: keyof Thresholds; label: string; step: number }> = [
    { key: 'opticalMinDbm', label: 'Rx óptico mínimo (dBm)', step: 0.1 },
    { key: 'opticalCriticalDbm', label: 'Rx óptico crítico (dBm)', step: 0.1 },
    { key: 'latencyWarnMs', label: 'Latencia aviso (ms)', step: 1 },
    { key: 'latencyCriticalMs', label: 'Latencia crítica (ms)', step: 1 },
    { key: 'lossWarnPct', label: 'Pérdida de paquetes aviso (%)', step: 0.1 }
  ];
</script>

<div class="grid gap-5 lg:grid-cols-2">
  <div class="space-y-3">
    {#each thresholdFields as field}
      <label class="block">
        <span class="label">{field.label}</span>
        <input
          class="input mt-1"
          type="number"
          step={field.step}
          value={$dashboardConfig.thresholds[field.key]}
          on:change={(event) => {
            updateThreshold(field.key, Number(event.currentTarget.value));
            schedulePersist();
          }}
        />
      </label>
    {/each}
    <label class="flex items-center gap-2 text-sm text-surface-300">
      <input
        type="checkbox"
        class="h-4 w-4 accent-blue-500"
        checked={$dashboardConfig.notifications.enabled}
        on:change={(event) => {
          dashboardConfig.update((config) => ({
            ...config,
            notifications: { ...config.notifications, enabled: event.currentTarget.checked }
          }));
          schedulePersist();
        }}
      />
      Notificaciones de alertas habilitadas
    </label>
  </div>

  <div class="space-y-3">
    <label class="block">
      <span class="label">Refresco general (s)</span>
      <input
        class="input mt-1"
        type="number"
        min="2"
        max="3600"
        value={$dashboardConfig.refreshSeconds}
        on:change={(event) => {
          dashboardConfig.update((config) => ({ ...config, refreshSeconds: Number(event.currentTarget.value) }));
          schedulePersist();
        }}
      />
    </label>
    <label class="block">
      <span class="label">Refresco pantallas TV (s)</span>
      <input
        class="input mt-1"
        type="number"
        min="2"
        max="3600"
        value={$dashboardConfig.tv.refreshSeconds}
        on:change={(event) => {
          updateTv({ refreshSeconds: Number(event.currentTarget.value) });
          schedulePersist();
        }}
      />
    </label>
    <label class="block">
      <span class="label">Columnas en TV</span>
      <input
        class="input mt-1"
        type="number"
        min="1"
        max="4"
        value={$dashboardConfig.tv.columns}
        on:change={(event) => {
          updateTv({ columns: Number(event.currentTarget.value) });
          schedulePersist();
        }}
      />
    </label>
    <label class="block">
      <span class="label">Escala de tipografía TV</span>
      <input
        class="input mt-1"
        type="number"
        min="0.8"
        max="1.6"
        step="0.05"
        value={$dashboardConfig.tv.fontScale}
        on:change={(event) => {
          updateTv({ fontScale: Number(event.currentTarget.value) });
          schedulePersist();
        }}
      />
    </label>
    <label class="flex items-center gap-2 text-sm text-surface-300">
      <input
        type="checkbox"
        class="h-4 w-4 accent-blue-500"
        checked={$dashboardConfig.tv.showClock}
        on:change={(event) => {
          updateTv({ showClock: event.currentTarget.checked });
          schedulePersist();
        }}
      />
      Mostrar reloj en pantallas de sala
    </label>
  </div>
</div>
