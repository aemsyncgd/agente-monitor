<script lang="ts">
  import { onMount } from 'svelte';
  import { goto } from '$app/navigation';
  // Ruta legacy: las pantallas viven ahora en /tv/s/<id>; el contenido fijo
  // fue reemplazado por la pantalla diseñada `backbone`.
  onMount(() => {
    void goto('/tv/s/backbone', { replaceState: true });
  });
</script>
