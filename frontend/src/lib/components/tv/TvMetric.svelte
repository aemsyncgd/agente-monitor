<script lang="ts">
  export let label: string;
  export let value: string | number;
  export let unit = '';
  export let tone: 'ok' | 'warn' | 'crit' | 'info' = 'info';

  const tones: Record<string, string> = {
    ok: 'text-emerald-300',
    warn: 'text-amber-300',
    crit: 'text-red-400',
    info: 'text-blue-300'
  };
</script>

<div class="rounded-2xl border-2 border-surface-700 bg-[#0b1220] px-6 py-4">
  <p class="text-base font-semibold uppercase tracking-[0.18em] text-surface-400">{label}</p>
  <p class="tabular mt-1 text-5xl font-bold leading-tight {tones[tone]}">
    {value}{#if unit}<span class="ml-2 text-2xl font-medium text-surface-400">{unit}</span>{/if}
  </p>
</div>
