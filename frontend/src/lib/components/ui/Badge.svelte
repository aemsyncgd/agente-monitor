<script lang="ts">
  export let tone: 'ok' | 'warn' | 'crit' | 'info' | 'neutral' = 'neutral';
  export let label: string;

  const tones: Record<string, string> = {
    ok: 'border-ok/30 bg-ok/10 text-ok',
    warn: 'border-warn/30 bg-warn/10 text-warn',
    crit: 'border-crit/30 bg-crit/10 text-crit',
    info: 'border-info/30 bg-info/10 text-info',
    neutral: 'border-surface-600 bg-surface-800 text-surface-300'
  };
</script>

<span class="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider {tones[tone]}">
  <span class="h-1.5 w-1.5 rounded-full bg-current opacity-80"></span>
  {label}
</span>
