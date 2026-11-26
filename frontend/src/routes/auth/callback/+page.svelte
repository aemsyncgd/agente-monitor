<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  import { completeLogin } from '$lib/auth/oidc';
  import { base } from '$app/paths';
  import { withBase } from '$lib/config/navigation';

  let error = '';

  onMount(() => {
    void (async () => {
      try {
        const next = await completeLogin();
        await goto(withBase(next), { replaceState: true });
      } catch (err) {
        error = err instanceof Error ? err.message : 'No se pudo completar el inicio de sesión.';
      }
    })();
  });
</script>

<svelte:head><title>Verificando sesión · Agente Monitor</title></svelte:head>

<div class="mx-auto max-w-md py-16 text-center">
  {#if error}
    <p class="rounded-lg border border-crit/40 bg-crit/10 p-4 text-sm text-red-200">{error}</p>
    <a class="btn mt-4 inline-flex" href={`${base}/login`}>Volver a iniciar sesión</a>
  {:else}
    <p class="text-sm text-surface-400">Verificando identidad y permisos…</p>
  {/if}
</div>
