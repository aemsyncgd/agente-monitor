<script lang="ts">
  import Card from '$lib/components/ui/Card.svelte';
  import Badge from '$lib/components/ui/Badge.svelte';
  import WidgetEditor from '$lib/components/config/WidgetEditor.svelte';
  import OperationalSettings from '$lib/components/config/OperationalSettings.svelte';
  import DeviceRegistry from '$lib/components/config/DeviceRegistry.svelte';
  import { configSource, configState, persistConfig } from '$lib/stores/config';
</script>

<svelte:head><title>Configuración · Agente Monitor</title></svelte:head>

<div class="space-y-4">
  <div class="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-surface-700 bg-surface-900/70 p-3">
    <div class="flex flex-wrap items-center gap-2 text-sm text-surface-400">
      <Badge tone={$configSource === 'demo' ? 'warn' : 'ok'} label={$configSource === 'demo' ? 'Config demo local' : 'Config del backend'} />
      <span>Los cambios se guardan automáticamente y también puedes forzar el guardado.</span>
      {#if $configState.error}<span class="text-crit">{$configState.error}</span>{/if}
    </div>
    <button class="btn btn-primary text-xs" type="button" disabled={$configState.saving} on:click={() => void persistConfig()}>
      {$configState.saving ? 'Guardando…' : 'Guardar ahora'}
    </button>
  </div>

  <Card title="Widgets, vistas y visibilidad" subtitle="Define dónde aparece cada módulo, incluidas las pantallas /tv/*">
    <WidgetEditor />
  </Card>

  <Card title="Parámetros operativos" subtitle="Umbrales, notificaciones e intervalos de consulta">
    <OperationalSettings />
  </Card>

  <Card title="Registro de equipos" subtitle="Los identificadores nuevos se anexan solos con valores por defecto seguros">
    <DeviceRegistry />
  </Card>
</div>
