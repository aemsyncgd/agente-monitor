<script lang="ts">
  import { toneColor, type TvTone } from './tv-utils';

  export let label: string;
  export let value: number;
  export let tone: TvTone = 'info';
  export let caption = '';
  export let size = 190;

  const radius = 82;
  const circumference = 2 * Math.PI * radius;
  $: dash = (Math.max(0, Math.min(100, value)) / 100) * circumference;
  $: color = toneColor[tone];
</script>

<div class="flex flex-col items-center justify-center gap-2" style="min-height: {size}px">
  <div class="relative" style="width: {size}px; height: {size}px">
    <svg viewBox="0 0 200 200" class="h-full w-full -rotate-90" aria-hidden="true">
      <circle cx="100" cy="100" r={radius} fill="none" stroke="rgba(148,163,184,0.12)" stroke-width="12" />
      <circle
        cx="100"
        cy="100"
        r={radius}
        fill="none"
        stroke={color}
        stroke-width="12"
        stroke-linecap="round"
        stroke-dasharray="{dash} {circumference}"
        class="transition-[stroke-dasharray,stroke] duration-700 ease-out"
        style="filter: drop-shadow(0 0 10px {color}66)"
      />
    </svg>
    <div class="absolute inset-0 flex flex-col items-center justify-center">
      <span class="tabular text-5xl font-bold leading-none tracking-tight" style="color: {color}">{Math.round(value)}</span>
      <span class="mt-1 text-[10px] font-semibold uppercase tracking-[0.28em] text-slate-500">%</span>
    </div>
  </div>
  <div class="text-center">
    <p class="text-sm font-semibold uppercase tracking-[0.18em] text-slate-300">{label}</p>
    {#if caption}<p class="mt-0.5 text-xs text-slate-500">{caption}</p>{/if}
  </div>
</div>
