<script lang="ts">
  import AccordionCard from '$lib/components/ui/AccordionCard.svelte';
  import Badge from '$lib/components/ui/Badge.svelte';
  import WidgetEditor from '$lib/components/config/WidgetEditor.svelte';
  import OperationalSettings from '$lib/components/config/OperationalSettings.svelte';
  import ScanningSettings from '$lib/components/config/ScanningSettings.svelte';
  import ReporteTelegramSettings from '$lib/components/config/ReporteTelegramSettings.svelte';
  import DeviceRegistry from '$lib/components/config/DeviceRegistry.svelte';
  import LogSettings from '$lib/components/config/LogSettings.svelte';
  import TvScreenDesigner from '$lib/components/config/TvScreenDesigner.svelte';
  import { configSource, configState, persistConfig } from '$lib/stores/config';

  type ConfigSection = 'widgets' | 'operational' | 'scanning' | 'reporte' | 'devices' | 'logs' | 'tvScreens';

  // Una sola tarjeta abierta a la vez; ninguna abierta al entrar.
  let openSection: ConfigSection | null = null;

  function toggleSection(section: ConfigSection): void {
    openSection = openSection === section ? null : section;
  }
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

  <AccordionCard
    title="Widgets, vistas y visibilidad"
    subtitle="Define dónde aparece cada módulo, incluidas las pantallas /tv/*"
    open={openSection === 'widgets'}
    onToggle={() => toggleSection('widgets')}
  >
    <WidgetEditor />
  </AccordionCard>

  <AccordionCard
    title="Parámetros operativos"
    subtitle="Umbrales, notificaciones e intervalos de consulta"
    open={openSection === 'operational'}
    onToggle={() => toggleSection('operational')}
  >
    <OperationalSettings />
  </AccordionCard>

  <AccordionCard
    title="Configuración de escaneo"
    subtitle="Tiempos de escaneo, conexiones y parámetros OLT"
    open={openSection === 'scanning'}
    onToggle={() => toggleSection('scanning')}
  >
    <ScanningSettings />
  </AccordionCard>

  <AccordionCard
    title="Reporte Telegram"
    subtitle="Horarios, equipos e interfaces con gráfico histórico; envío inmediato"
    open={openSection === 'reporte'}
    onToggle={() => toggleSection('reporte')}
  >
    <ReporteTelegramSettings />
  </AccordionCard>

  <AccordionCard
    title="Registro de equipos"
    subtitle="Los identificadores nuevos se anexan solos con valores por defecto seguros"
    open={openSection === 'devices'}
    onToggle={() => toggleSection('devices')}
  >
    <DeviceRegistry />
  </AccordionCard>

  <AccordionCard
    title="Configuración Logs"
    subtitle="Tipos de log de equipos (MikroTik/switch/OLT) y de clientes (ONU/PPPoE/óptica) que se muestran en el panel Logs"
    open={openSection === 'logs'}
    onToggle={() => toggleSection('logs')}
  >
    <LogSettings />
  </AccordionCard>

  <AccordionCard
    title="Pantallas TV"
    subtitle="Diseña y administra las pantallas de sala"
    open={openSection === 'tvScreens'}
    onToggle={() => toggleSection('tvScreens')}
  >
    <TvScreenDesigner />
  </AccordionCard>
</div>
