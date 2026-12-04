<script lang="ts">
  import '../app.css';
  import { onMount } from 'svelte';
  import AppShell from '$lib/components/layout/AppShell.svelte';
  import RouteGuard from '$lib/components/layout/RouteGuard.svelte';
  import { startAuth } from '$lib/stores/auth';
  import { initDashboardConfig } from '$lib/stores/config';
  import { startPolling, stopPolling } from '$lib/stores/snapshot';
  import { startLogsPolling, stopLogsPolling } from '$lib/stores/logs';

  onMount(() => {
    startAuth();
    void initDashboardConfig();
    startPolling();
    // Los 4 indicadores del menú Logs se alimentan aunque el operador esté en
    // otra página; la página Logs se suma con su propio contador de suscriptores.
    startLogsPolling();
    return () => {
      stopLogsPolling();
      stopPolling();
    };
  });
</script>

<RouteGuard>
  <AppShell>
    <slot />
  </AppShell>
</RouteGuard>
