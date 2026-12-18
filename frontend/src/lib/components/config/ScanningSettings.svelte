<script lang="ts">
  import { dashboardConfig, schedulePersist } from '$lib/stores/config';
  import type { ScanningConfig, ScanningField } from '$lib/types';

  // Campos del configuración de escaneo
  const scanningFields: ScanningField[] = [
    { key: 'scanIntervalSeconds', label: 'Intervalo de escaneo (s)', step: 30, type: 'range', min: 10, max: 600 },
    { key: 'walkDelaySeconds', label: 'Retardo entre walks (s)', step: 1, type: 'range', min: 0, max: 10 },
    { key: 'parallelOltScans', label: 'OLTs en paralelo', step: 1, type: 'range', min: 1, max: 10 },
    { key: 'snmpTimeoutSeconds', label: 'Timeout SNMP (s)', step: 5, type: 'range', min: 5, max: 60 },
    { key: 'maxRetries', label: 'Máx. reintentos SNMP', step: 1, type: 'range', min: 1, max: 5 },
    { key: 'g2bModeEnabled', label: 'Modo G2B para potencia óptica', step: 1, type: 'boolean' },
    { key: 'batchSizeG2B', label: 'Tamaño lote G2B', step: 1, type: 'range', min: 8, max: 32 }
  ];
</script>

<div class="grid gap-5 lg:grid-cols-2">
  <div>
    {#each scanningFields as field}
      {#if field.type === 'boolean'}
        <label class="block">
          <span class="label">{field.label}</span>
          <input
            class="input mt-1"
            type="checkbox"
            checked={$dashboardConfig.scanning[field.key] as boolean}
            on:change={(event) => {
              dashboardConfig.update((config) => ({
                ...config,
                scanning: { ...config.scanning, [field.key]: event.currentTarget.checked }
              }));
              schedulePersist();
            }}
          />
        </label>
      {:else}
        <label class="block">
          <span class="label">{field.label}</span>
          <input
            class="input mt-1"
            type="number"
            step={field.step}
            min={field.min}
            max={field.max}
            value={$dashboardConfig.scanning[field.key]}
            on:change={(event) => {
              dashboardConfig.update((config) => ({
                ...config,
                scanning: { ...config.scanning, [field.key]: Number(event.currentTarget.value) }
              }));
              schedulePersist();
            }}
          />
        </label>
      {/if}
    {/each}
  </div>

  <div>
    <p class="text-xs text-surface-500">
      <strong>Impacto en el rendimiento:</strong> Los cambios aplicados aquí afectan directamente
      la velocidad de los ciclos de escaneo de OLTs. Valores más bajos ofrecen mayor frescura de datos
      pero pueden aumentar la carga en las OLTs y provocar timeouts si el host tiene recursos limitados.
    </p>
    <p class="text-xs text-surface-500">
      <strong>Recomendación:</strong> Para operaciones en tiempo real con detección de segundos, se sugiere:
    </p>
    <ul class="list-disc list-inside mt-1 text-sm">
      <li>walkDelaySeconds: 0.5 - 1</li>
      <li>parallelOltScans: 3 - 5 (para 8-12 OLTs)</li>
      <li>snmpTimeoutSeconds: 10 - 15</li>
      <li>scanIntervalSeconds: 15 - 30 (para detección cercana a real-time)</li>
    </ul>
  </div>
</div>
