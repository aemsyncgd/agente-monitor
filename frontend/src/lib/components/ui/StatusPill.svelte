<script lang="ts">
  import type { Health } from '$lib/types';

  export let status: Health = 'unknown';

  const styles: Record<Health, string> = {
    ok: 'border-ok/30 bg-ok/10 text-ok',
    warning: 'border-warn/30 bg-warn/10 text-warn',
    critical: 'border-crit/30 bg-crit/10 text-crit',
    unknown: 'border-surface-600 bg-surface-800 text-surface-400'
  };
  const labels: Record<Health, string> = {
    ok: 'OK',
    warning: 'Alerta',
    critical: 'Caído',
    unknown: 'Sin dato'
  };
</script>

<span class="inline-flex items-center gap-1.5 whitespace-nowrap rounded-md border px-2 py-0.5 text-[11px] font-semibold {styles[status]}">
  <span class="h-1.5 w-1.5 rounded-full bg-current"></span>
  {labels[status]}
</span>
