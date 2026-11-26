<script lang="ts">
  import type { Health } from '$lib/types';

  export let label: string;
  export let value: string | number;
  export let unit = '';
  export let hint = '';
  export let tone: 'default' | 'ok' | 'warn' | 'crit' | 'info' = 'default';
  export let status: Health | undefined = undefined;

  const tones: Record<string, string> = {
    default: 'text-surface-100',
    ok: 'text-ok',
    warn: 'text-warn',
    crit: 'text-crit',
    info: 'text-info'
  };
</script>

<div class="panel flex min-w-0 flex-col justify-between gap-2 p-4">
  <div class="flex items-center justify-between gap-2">
    <span class="label truncate">{label}</span>
    {#if status}
      <span
        class="h-2 w-2 shrink-0 rounded-full"
        class:bg-ok={status === 'ok'}
        class:bg-warn={status === 'warning'}
        class:bg-crit={status === 'critical'}
        class:bg-surface-500={status === 'unknown'}
      ></span>
    {/if}
  </div>
  <div class="flex items-baseline gap-1.5">
    <strong class="tabular text-2xl font-semibold leading-none {tones[tone]}">{value}</strong>
    {#if unit}<span class="text-xs text-surface-400">{unit}</span>{/if}
  </div>
  {#if hint}<p class="truncate text-[11px] text-surface-500">{hint}</p>{/if}
  <slot />
</div>
