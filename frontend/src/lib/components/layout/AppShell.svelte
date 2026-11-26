<script lang="ts">
  import { page } from '$app/stores';
  import { base } from '$app/paths';
  import Sidebar from './Sidebar.svelte';
  import Badge from '../ui/Badge.svelte';
  import ToastHost from '../ui/ToastHost.svelte';
  import { localPath, pageTitle, sectionEyebrow } from '$lib/config/navigation';
  import { clearSession } from '$lib/auth/session';
  import { envConfig } from '$lib/config/env';
  import { isTvRoute } from '$lib/auth/permissions';
  import { auth } from '$lib/stores/auth';
  import { polling, refreshNow, snapshot } from '$lib/stores/snapshot';

  let mobileOpen = false;
  let sidebarCollapsed = false;

  $: pathname = localPath($page.url.pathname);
  $: heading = pageTitle(pathname);
  $: eyebrow = sectionEyebrow(pathname);
  $: tv = isTvRoute(pathname);
  $: simulated = $snapshot.source === 'demo';
  $: live = !simulated && !$polling.error;

  function formatTime(iso: string | null): string {
    if (!iso) return '—';
    return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  }
</script>

{#if tv}
  <!-- Las rutas /tv/* nunca renderizan navegación, formularios ni acciones de escritura. -->
  <slot />
{:else}
  <div class="min-h-screen bg-[#070b14] text-slate-200">
    <Sidebar bind:mobileOpen bind:collapsed={sidebarCollapsed} />

    <div class="transition-[padding] duration-300 ease-out {sidebarCollapsed ? 'lg:pl-[76px]' : 'lg:pl-[264px]'}">
      <header class="sticky top-0 z-30 border-b border-white/[0.06] bg-[#070b14]/85 backdrop-blur-xl">
        <div class="mx-auto flex max-w-[1700px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div class="flex min-w-0 items-center gap-3">
            <button
              type="button"
              class="rounded-lg border border-white/10 p-2 text-slate-400 transition hover:bg-white/5 hover:text-white lg:hidden"
              aria-label="Abrir menú"
              on:click={() => (mobileOpen = true)}
            >
              <svg class="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 6h16M4 12h16M4 18h16" /></svg>
            </button>
            <div class="min-w-0">
              <p class="text-[10px] font-semibold uppercase tracking-[0.24em] text-sky-400/80">{eyebrow}</p>
              <h1 class="truncate text-xl font-semibold tracking-tight text-white sm:text-2xl">{heading}</h1>
            </div>
          </div>

          <div class="flex flex-wrap items-center gap-2 text-xs">
            <span class="hidden items-center gap-2 rounded-full border border-white/10 bg-white/[0.03] px-3 py-1.5 text-slate-400 md:flex">
              <span class="h-1.5 w-1.5 rounded-full {live ? 'bg-emerald-400 shadow-[0_0_10px_#34d399]' : simulated ? 'bg-amber-400' : 'bg-rose-400'}"></span>
              {formatTime($polling.lastUpdate)} · {$polling.ticks} ciclos
            </span>
            {#if simulated}
              <Badge tone="warn" label="Datos simulados" />
            {:else if envConfig.demoMode}
              <Badge tone="info" label="Demo activo · datos reales" />
            {:else}
              <Badge tone="ok" label="Backend conectado" />
            {/if}
            {#if $polling.error}
              <span class="max-w-[200px] truncate text-rose-300" title={$polling.error}>{$polling.error}</span>
            {/if}
            <button class="btn px-2.5 py-1.5 text-xs" type="button" disabled={$polling.loading} on:click={() => void refreshNow()}>
              {$polling.loading ? 'Actualizando…' : 'Actualizar'}
            </button>
            <span class="rounded-md border border-white/10 bg-white/[0.04] px-2 py-1 uppercase tracking-wide text-slate-400">
              {$auth.session.source === 'demo' ? 'demo' : $auth.session.role}
            </span>
            {#if $auth.session.source === 'oidc'}
              <button class="text-slate-500 transition hover:text-white" type="button" on:click={() => clearSession()}>Salir</button>
            {/if}
          </div>
        </div>
      </header>

      <main class="mx-auto max-w-[1700px] px-4 py-6 sm:px-6">
        <slot />
      </main>
      <footer class="mx-auto flex max-w-[1700px] flex-wrap items-center justify-between gap-2 px-4 pb-8 pt-2 text-[11px] text-slate-600 sm:px-6">
        <span>Agente Monitor · nueva interfaz</span>
        <span>Convivencia temporal con las vistas clásicas en <code class="text-slate-500">{base || '/'}</code></span>
      </footer>
      <ToastHost />
    </div>
  </div>
{/if}
