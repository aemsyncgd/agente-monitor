<script lang="ts">
  import { dismiss, toasts } from '$lib/stores/ui';

  const tones = {
    info: 'border-info/40 bg-surface-850 text-blue-100',
    success: 'border-ok/40 bg-surface-850 text-emerald-100',
    error: 'border-crit/40 bg-surface-850 text-red-100'
  } as const;
</script>

<div class="pointer-events-none fixed bottom-4 right-4 z-50 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2" aria-live="polite">
  {#each $toasts as item (item.id)}
    <div class="pointer-events-auto flex items-start justify-between gap-3 rounded-lg border px-3 py-2.5 text-xs shadow-panel {tones[item.kind]}">
      <span>{item.message}</span>
      <button class="shrink-0 text-surface-400 hover:text-surface-200" on:click={() => dismiss(item.id)} aria-label="Cerrar aviso">×</button>
    </div>
  {/each}
</div>
