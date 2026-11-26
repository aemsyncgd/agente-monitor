<script lang="ts">
  import Card from '$lib/components/ui/Card.svelte';
  import AccessList from '$lib/components/admin/AccessList.svelte';
  import TvTokens from '$lib/components/admin/TvTokens.svelte';
</script>

<svelte:head><title>Accesos · Agente Monitor</title></svelte:head>

<div class="space-y-4">
  <Card title="Control de acceso" subtitle="Ruta restringida al rol admin (guard en cliente + validación obligatoria en FastAPI)">
    <p class="text-sm leading-relaxed text-surface-400">
      La lista de usuarios permitidos y los tokens de sala deben verificarse en el backend en cada petición. Esta pantalla solo administra su
      configuración; nunca sustituye la validación de JWT ni el CORS restrictivo.
    </p>
  </Card>

  <AccessList />
  <TvTokens />
</div>
