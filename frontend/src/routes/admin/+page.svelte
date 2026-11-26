<script lang="ts">
  import Card from '$lib/components/ui/Card.svelte';
  import AccessList from '$lib/components/admin/AccessList.svelte';
  import TvTokens from '$lib/components/admin/TvTokens.svelte';
</script>

<svelte:head><title>Accesos · Agente Monitor</title></svelte:head>

<div class="space-y-4">
  <Card title="Control de acceso" subtitle="Pantalla provisional durante el rediseño de autenticación">
    <p class="text-sm leading-relaxed text-surface-400">
      Hasta que se active el nuevo sistema de autenticación, estas listas se guardan solo en este navegador;
      no otorgan accesos reales. Las pantallas TV funcionan sin token mientras tanto.
    </p>
  </Card>

  <AccessList />
  <TvTokens />
</div>
