<script lang="ts">
  export let description: string;
  export let stats: Array<{ label: string; value: string | number; tone?: 'default' | 'ok' | 'warn' | 'crit' }> = [];

  const tones: Record<string, string> = {
    default: 'text-slate-200',
    ok: 'text-emerald-300',
    warn: 'text-amber-300',
    crit: 'text-rose-300'
  };
</script>

<div class="mb-5 flex flex-wrap items-end justify-between gap-4">
  <p class="max-w-2xl text-sm leading-relaxed text-slate-400">{description}</p>
  {#if stats.length}
    <div class="flex flex-wrap gap-2">
      {#each stats as stat}
        <div class="rounded-lg border border-white/[0.07] bg-white/[0.025] px-3 py-1.5 text-right">
          <p class="tabular text-sm font-semibold {tones[stat.tone ?? 'default']}">{stat.value}</p>
          <p class="text-[10px] uppercase tracking-wider text-slate-500">{stat.label}</p>
        </div>
      {/each}
    </div>
  {/if}
</div>
