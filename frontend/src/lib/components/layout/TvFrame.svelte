<script lang="ts">
  import { onMount } from 'svelte';
  import { dashboardConfig } from '$lib/stores/config';
  import { polling, snapshot } from '$lib/stores/snapshot';
  import { toneOf } from '$lib/components/tv/tv-utils';

  export let view: string;
  export let heading: string;
  export let subheading = '';

  // Las vistas legacy conservan su rótulo; las pantallas diseñadas muestran
  // su identificador tal cual.
  $: viewLabel = view === 'olts' ? 'Red óptica' : view === 'backbone' ? 'Backbone' : view;

  let now = new Date();
  let lastActivity = Date.now();
  let cursorHidden = false;

  function activity(): void {
    lastActivity = Date.now();
    if (cursorHidden) {
      document.body.classList.remove('tv-cursor-hidden');
      cursorHidden = false;
    }
  }

  onMount(() => {
    const events: Array<keyof WindowEventMap> = ['mousemove', 'keydown', 'touchstart', 'pointerdown'];
    events.forEach((event) => window.addEventListener(event, activity, { passive: true }));
    const clock = setInterval(() => {
      now = new Date();
      if (!cursorHidden && Date.now() - lastActivity > $dashboardConfig.tv.hideCursorMs) {
        document.body.classList.add('tv-cursor-hidden');
        cursorHidden = true;
      }
    }, 1000);
    return () => {
      clearInterval(clock);
      events.forEach((event) => window.removeEventListener(event, activity));
      document.body.classList.remove('tv-cursor-hidden');
    };
  });

  $: simulated = $snapshot.source === 'demo';
  $: tone = toneOf($snapshot.summary.health);
  $: dot = tone === 'ok' ? '#34d399' : tone === 'warn' ? '#fbbf24' : tone === 'crit' ? '#f87171' : '#60a5fa';
  $: badgeClass = simulated
    ? 'bg-amber-400/10 text-amber-300 ring-amber-400/30'
    : 'bg-white/5 text-slate-300 ring-white/10';
</script>

<div
  class="tv-grid relative flex h-screen min-h-[620px] flex-col overflow-hidden bg-[#050913] text-slate-100 selection:bg-sky-400/30"
  style="font-size: {$dashboardConfig.tv.fontScale}rem"
>
  <div class="pointer-events-none absolute -left-40 -top-56 h-[36rem] w-[36rem] rounded-full bg-sky-500/10 blur-[120px]"></div>
  <div class="pointer-events-none absolute -bottom-56 -right-40 h-[34rem] w-[34rem] rounded-full bg-indigo-500/10 blur-[130px]"></div>
  <div class="absolute inset-x-0 top-0 h-0.5 bg-gradient-to-r from-transparent via-sky-400/70 to-transparent"></div>

  <header class="relative z-10 flex shrink-0 flex-wrap items-center justify-between gap-4 border-b border-white/[0.07] bg-[#070d19]/75 px-7 py-4 backdrop-blur-sm">
    <div class="flex min-w-0 items-center gap-4">
      <div class="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border border-sky-400/25 bg-sky-400/10 text-xl text-sky-300 shadow-[0_0_30px_-10px_#38bdf8]">◎</div>
      <div class="min-w-0">
        <p class="text-[10px] font-bold uppercase tracking-[0.3em] text-sky-400/90">
          Agente Monitor · {viewLabel} · Sala
        </p>
        <h1 class="truncate text-3xl font-semibold leading-tight tracking-tight text-white xl:text-4xl">{heading}</h1>
        {#if subheading}<p class="mt-0.5 text-xs text-slate-400">{subheading}</p>{/if}
      </div>
    </div>

    <div class="flex items-center gap-5">
      {#if $dashboardConfig.tv.showClock}
        <div class="text-right">
          <p class="tabular text-3xl font-semibold leading-none tracking-tight text-white xl:text-4xl">
            {now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}<span class="ml-1 text-lg text-slate-500">{now.toLocaleTimeString([], { second: '2-digit' })}</span>
          </p>
          <p class="mt-1 text-[11px] uppercase tracking-[0.16em] text-slate-500">
            {now.toLocaleDateString([], { weekday: 'long', day: '2-digit', month: 'short' })}
          </p>
        </div>
      {/if}
      <div class="flex flex-col items-end gap-1.5 border-l border-white/10 pl-5">
        <span class="inline-flex items-center gap-2 rounded-full px-2.5 py-1 text-[10px] font-bold uppercase tracking-[0.16em] ring-1 {badgeClass}">
          <span class="tv-pulse h-1.5 w-1.5 rounded-full" style="background: {simulated ? '#fbbf24' : dot}"></span>
          {simulated ? 'Demo · simulado' : 'Datos reales'}
        </span>
        <span class="text-[10px] uppercase tracking-[0.14em] text-slate-500">Solo lectura · {$dashboardConfig.tv.refreshSeconds}s</span>
      </div>
    </div>
  </header>

  <main class="relative z-10 min-h-0 flex-1 px-7 py-5">
    <slot />
  </main>

  <footer class="relative z-10 flex shrink-0 items-center justify-between gap-4 border-t border-white/[0.06] bg-[#070d19]/85 px-7 py-2.5 text-[11px] text-slate-500 backdrop-blur-sm">
    <span class="flex items-center gap-2">
      <span class="h-1.5 w-1.5 rounded-full" style="background: {dot}"></span>
      Salud: {$snapshot.summary.health.toUpperCase()}
    </span>
    <span>Actualizado {$polling.lastUpdate ? new Date($polling.lastUpdate).toLocaleTimeString() : '—'}</span>
    <span>Agente Monitor · pantalla de sala</span>
  </footer>
</div>
