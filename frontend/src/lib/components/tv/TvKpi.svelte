<script lang="ts">
  import Sparkline from '../ui/Sparkline.svelte';
  import { toneColor, type TvTone } from './tv-utils';

  export let label: string;
  export let value: string | number;
  export let unit = '';
  export let tone: TvTone = 'info';
  export let hint = '';
  export let progress: number | null = null;
  export let trend: number[] = [];

  $: color = toneColor[tone];
</script>

<div class="relative flex min-h-[132px] flex-col justify-between overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.025] px-5 py-4">
  <div class="absolute inset-x-0 top-0 h-px opacity-60" style="background: linear-gradient(90deg, transparent, {color}, transparent)"></div>
  <div class="flex items-start justify-between gap-2">
    <p class="text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-400">{label}</p>
    <span class="mt-1 h-2 w-2 shrink-0 rounded-full" style="background: {color}; box-shadow: 0 0 10px {color}"></span>
  </div>
  <div class="flex items-end justify-between gap-3">
    <p class="tabular text-4xl font-bold leading-none tracking-tight" style="color: {color}">
      {value}{#if unit}<span class="ml-1.5 text-base font-medium text-slate-400">{unit}</span>{/if}
    </p>
    {#if trend.length > 1}
      <div class="w-20 shrink-0 opacity-80"><Sparkline values={trend.slice(-24)} {color} height={30} /></div>
    {/if}
  </div>
  {#if progress !== null}
    <div class="h-1.5 overflow-hidden rounded-full bg-white/[0.06]">
      <div class="h-full rounded-full transition-[width] duration-700" style="width: {Math.max(0, Math.min(100, progress))}%; background: {color}"></div>
    </div>
  {/if}
  {#if hint}<p class="text-[11px] text-slate-500">{hint}</p>{/if}
</div>
