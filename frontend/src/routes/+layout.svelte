<script lang="ts">
  import '../app.css';
  import { onMount } from 'svelte';
  import AppShell from '$lib/components/layout/AppShell.svelte';
  import RouteGuard from '$lib/components/layout/RouteGuard.svelte';
  import { startAuth } from '$lib/stores/auth';
  import { initDashboardConfig } from '$lib/stores/config';
  import { startPolling, stopPolling } from '$lib/stores/snapshot';

  onMount(() => {
    startAuth();
    void initDashboardConfig();
    startPolling();
    return () => stopPolling();
  });
</script>

<RouteGuard>
  <AppShell>
    <slot />
  </AppShell>
</RouteGuard>
