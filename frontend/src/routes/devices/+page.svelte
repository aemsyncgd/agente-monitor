<script lang="ts">
  import SectionHeader from '$lib/components/layout/SectionHeader.svelte';
  import DeviceGrid from '$lib/components/dashboard/DeviceGrid.svelte';
  import { snapshot } from '$lib/stores/snapshot';

  $: devices = $snapshot.devices;
</script>

<svelte:head><title>Dispositivos · Agente Monitor</title></svelte:head>

<SectionHeader
  description="Inventario vivo de equipos descubiertos y anexados automáticamente desde Redis e InfluxDB."
  stats={[
    { label: 'Equipos', value: devices.length },
    { label: 'Online', value: devices.filter((item) => item.status === 'ok').length, tone: 'ok' },
    { label: 'Offline', value: devices.filter((item) => item.status === 'critical' || item.status === 'unknown').length, tone: 'crit' }
  ]}
/>

<DeviceGrid limit={48} />
