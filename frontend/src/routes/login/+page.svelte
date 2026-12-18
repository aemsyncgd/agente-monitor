<script lang="ts">
  import { base } from '$app/paths';
</script>

<svelte:head><title>Acceso · Agente Monitor</title></svelte:head>

<div class="mx-auto flex max-w-md flex-col gap-4 py-12">
  <div class="panel p-6">
    <p class="label">Agente Monitor</p>
    <h2 class="mt-1 text-2xl font-semibold text-surface-100">Acceso sin clave</h2>
    <p class="mt-2 text-sm leading-relaxed text-surface-400">
      La autenticación se está rediseñando. Accede directamente al dashboard.
    </p>
    <a class="btn btn-primary mt-5 justify-center" href={`${base}/`}>Ir al dashboard</a>
  </div>
</div>
