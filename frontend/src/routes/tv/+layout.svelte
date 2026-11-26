<script lang="ts">
  import { browser } from '$app/environment';
  import { onDestroy } from 'svelte';
  import { dashboardConfig } from '$lib/stores/config';
  import { setPollingOverride } from '$lib/stores/snapshot';

  // El intervalo de las pantallas se lee de la configuración dinámica del sistema.
  $: if (browser && $dashboardConfig.tv.refreshSeconds > 0) {
    setPollingOverride($dashboardConfig.tv.refreshSeconds);
  }

  onDestroy(() => {
    if (browser) setPollingOverride(null);
  });
</script>

<slot />
