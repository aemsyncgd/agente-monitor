<script lang="ts">
  export let title = 'Sin datos';
  export let detail = '';
</script>

<div class="flex min-h-[140px] flex-col items-center justify-center gap-2 text-center">
  <div class="flex h-10 w-10 items-center justify-center rounded-full border border-surface-700 bg-surface-850 text-surface-400">
    —
  </div>
  <p class="text-sm font-medium text-surface-300">{title}</p>
  {#if detail}<p class="max-w-md text-xs text-surface-500">{detail}</p>{/if}
</div>
