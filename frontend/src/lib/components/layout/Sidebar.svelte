<script lang="ts">
  import { browser } from '$app/environment';
  import { onMount } from 'svelte';
  import { base } from '$app/paths';
  import { page } from '$app/stores';
  import { localPath, navigation, isGroup, type NavItem } from '$lib/config/navigation';
  import { canAccess } from '$lib/auth/permissions';
  import { auth } from '$lib/stores/auth';
  import { snapshot } from '$lib/stores/snapshot';
  import { logsState } from '$lib/stores/logs';
  import { countLogIndicators } from '$lib/logs/indicator-counts';
  import { countOfflineDevices } from '$lib/devices/topology';
  import NavIcon from './NavIcon.svelte';

  export let mobileOpen = false;
  export let collapsed = false;
  export let onClose: () => void = () => {};

  let expanded: Record<string, boolean> = { nodes: true };
  let flyout: string | null = null;
  let flyoutTop = 0;

  function groupHref(entry: { href?: string; children: NavItem[] }): string {
    return entry.href ?? entry.children[0]?.href ?? '/';
  }

  function openFlyout(entryId: string, event: Event): void {
    if (!collapsed) return;
    flyoutTop = (event.currentTarget as HTMLElement).getBoundingClientRect().top;
    flyout = entryId;
  }

  function closeFlyout(): void {
    flyout = null;
  }

  onMount(() => {
    if (browser) collapsed = localStorage.getItem('monitor.sidebar.collapsed') === '1';
  });

  function toggleCollapsed(): void {
    collapsed = !collapsed;
    if (browser) localStorage.setItem('monitor.sidebar.collapsed', collapsed ? '1' : '0');
  }

  function href(path: string): string {
    return path === '/' ? `${base}/` : `${base}${path}`;
  }

  /** Las secciones protegidas siguen visibles; al pulsarlas se abre la sesión local. */
  function target(path: string): string {
    return allowed(path) ? href(path) : `${base}/login?next=${encodeURIComponent(path)}`;
  }

  function active(path: string): boolean {
    const current = localPath($page.url.pathname);
    return path === '/' ? current === '/' : current === path || current.startsWith(`${path}/`);
  }

  function allowed(path: string): boolean {
    return canAccess($auth.session, path);
  }

  function badge(item: NavItem): string {
    if (item.badge === 'alerts') return String($snapshot.summary.criticalAlerts + $snapshot.summary.warningAlerts);
    if (item.badge === 'offline') return String(offlineCount());
    return '';
  }

  function offlineCount(): number {
    return countOfflineDevices($snapshot.devices, $snapshot.ping);
  }

  function offlineBadgeClass(count: number): string {
    if (count <= 0) return 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-400/20';
    if (count >= 5) return 'bg-rose-500/15 text-rose-300 ring-1 ring-rose-400/20';
    if (count >= 3) return 'bg-orange-500/15 text-orange-300 ring-1 ring-orange-400/20';
    return 'bg-amber-500/15 text-amber-300 ring-1 ring-amber-400/20';
  }

  function windowLabel(minutes: number): string {
    if (minutes === 1440) return '24 h';
    if (minutes >= 1440 && minutes % 1440 === 0) return `${minutes / 1440} d`;
    return `${Math.round(minutes / 60)} h`;
  }

  // Solo para el menú: suma equipos + clientes (ONU/PPPoE) + ópticas. El panel
  // central mantiene las secciones separadas.
  $: logCounts = countLogIndicators($logsState);
  $: logWin = windowLabel($logsState.minutes);
  $: logIndicators = [
    {
      key: 'critical',
      value: logCounts.critical,
      cls: 'bg-rose-500/15 text-rose-300 ring-1 ring-rose-400/20',
      title: `Logs · críticos (danger / alto) · ${logWin}`
    },
    {
      key: 'warning',
      value: logCounts.warning,
      cls: 'bg-amber-500/15 text-amber-300 ring-1 ring-amber-400/20',
      title: `Logs · avisos · ${logWin}`
    },
    {
      key: 'info',
      value: logCounts.info,
      cls: 'bg-sky-500/15 text-sky-300 ring-1 ring-sky-400/20',
      title: `Logs · informativos · ${logWin}`
    },
    {
      key: 'total',
      value: logCounts.total,
      cls: 'bg-white/5 text-slate-300 ring-1 ring-white/10',
      title: `Logs · total de eventos · ${logWin}`
    }
  ];

  function navigate(): void {
    if (mobileOpen) onClose();
  }
</script>

{#if mobileOpen}
  <button
    class="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm lg:hidden"
    aria-label="Cerrar menú"
    on:click={onClose}
  ></button>
{/if}

<aside
  class="fixed inset-y-0 left-0 z-50 flex flex-col border-r border-white/5 bg-[#080d17]/95 backdrop-blur-xl transition-[width,transform] duration-300 ease-out lg:translate-x-0 {collapsed
    ? 'w-[76px]'
    : 'w-[264px]'} {mobileOpen ? 'translate-x-0' : '-translate-x-full'}"
>
  <div class="flex h-[68px] shrink-0 items-center gap-3 border-b border-white/5 px-4">
    <div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-sky-400/30 to-indigo-500/20 text-sky-300 ring-1 ring-sky-400/30">
      <span class="text-lg font-black">◎</span>
    </div>
    {#if !collapsed}
      <div class="min-w-0">
        <p class="truncate text-sm font-semibold tracking-tight text-white">Agente Monitor</p>
        <p class="text-[10px] uppercase tracking-[0.18em] text-slate-500">Network operations</p>
      </div>
    {/if}
  </div>

  <nav class="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="Secciones del dashboard">
    {#each navigation as entry}
      {#if isGroup(entry)}
        <div
          role="presentation"
          on:mouseenter={(event) => openFlyout(entry.id, event)}
          on:mouseleave={closeFlyout}
          on:focusin={(event) => openFlyout(entry.id, event)}
          on:focusout={closeFlyout}
        >
          <a
            href={target(groupHref(entry))}
            class="group flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-sm transition {entry.children.some((child) => active(child.href)) || active(groupHref(entry))
              ? 'bg-sky-400/10 text-white'
              : 'text-slate-400 hover:bg-white/5 hover:text-slate-100'}"
            title={collapsed ? entry.label : ''}
            on:click={() => {
              if (!collapsed) expanded[entry.id] = !expanded[entry.id];
              navigate();
            }}
          >
            <span class="shrink-0 text-slate-500 group-hover:text-sky-300"><NavIcon name={entry.icon} /></span>
            {#if !collapsed}
              <span class="flex-1 whitespace-nowrap">{entry.label}</span>
              <svg
                class="h-3.5 w-3.5 shrink-0 transition-transform {expanded[entry.id] ? 'rotate-90' : ''}"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
              ><path d="M9 5l7 7-7 7" /></svg>
            {/if}
          </a>

          {#if expanded[entry.id] && !collapsed}
            <div class="ml-5 mt-1 space-y-1 border-l border-white/10 pl-3">
              {#each entry.children as child}
                {@const locked = !allowed(child.href)}
                <a
                  href={target(child.href)}
                  on:click={navigate}
                  title={child.label}
                  class="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] transition {active(child.href)
                    ? 'bg-white/10 text-white'
                    : locked
                      ? 'text-slate-500 hover:bg-white/5 hover:text-slate-300'
                      : 'text-slate-400 hover:bg-white/5 hover:text-slate-200'}"
                >
                  <span class="shrink-0"><NavIcon name={child.icon} size={15} /></span>
                  <span class="truncate">{child.label}</span>
                  {#if locked}<span class="ml-auto text-[10px] text-amber-400/80" aria-label="Requiere sesión">◇</span>{/if}
                </a>
              {/each}
            </div>
          {/if}

          {#if collapsed && flyout === entry.id}
            <div
              class="fixed left-[76px] z-[60] w-52 rounded-xl border border-white/10 bg-[#0d1424]/98 p-2 shadow-2xl backdrop-blur-xl"
              style="top: {flyoutTop}px"
              role="menu"
              aria-label="{entry.label} · submenú"
            >
              {#each entry.children as child}
                <a
                  href={target(child.href)}
                  role="menuitem"
                  class="flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] text-slate-300 transition hover:bg-white/10 hover:text-white"
                  on:click={() => {
                    closeFlyout();
                    navigate();
                  }}
                >
                  <span class="shrink-0"><NavIcon name={child.icon} size={15} /></span>
                  <span class="truncate">{child.label}</span>
                </a>
              {/each}
            </div>
          {/if}
        </div>
      {:else}
        {@const locked = !allowed(entry.href)}
        <a
          href={target(entry.href)}
          on:click={navigate}
          title={collapsed ? entry.label : ''}
          class="group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition {active(entry.href)
            ? 'bg-gradient-to-r from-sky-400/15 to-transparent text-white shadow-[inset_2px_0_0_0_#38bdf8]'
            : locked
              ? 'text-slate-500 hover:bg-white/5 hover:text-slate-300'
              : 'text-slate-400 hover:bg-white/5 hover:text-slate-100'}"
        >
          <span class="shrink-0 {active(entry.href) ? 'text-sky-300' : 'text-slate-500 group-hover:text-slate-300'}">
            <NavIcon name={entry.icon} />
          </span>
          {#if !collapsed}
            <span class="flex-1 whitespace-nowrap">{entry.label}</span>
            {#if entry.badge === 'alerts'}
              <span class="flex items-center gap-1" aria-label="Indicadores de logs">
                {#each logIndicators as chip (chip.key)}
                  <span
                    class="rounded-full px-1.5 py-1 text-[9px] font-bold leading-none tabular-nums {chip.cls}"
                    title={chip.title}
                  >{chip.value}</span>
                {/each}
              </span>
            {:else if entry.badge === 'offline'}
              {@const off = offlineCount()}
              <span
                class="rounded-full px-2 py-0.5 text-[10px] font-bold tabular-nums {offlineBadgeClass(off)}"
                title={off === 0 ? 'Sin equipos desconectados' : `${off} equipo${off === 1 ? '' : 's'} desconectado${off === 1 ? '' : 's'}`}
                aria-label={`Equipos desconectados: ${off}`}
              >
                {off}
              </span>
            {:else if badge(entry)}
              <span class="rounded-full bg-white/10 px-2 py-0.5 text-[10px] font-bold tabular text-slate-300 ring-1 ring-white/10">
                {badge(entry)}
              </span>
            {/if}
            {#if locked}<span class="text-[10px] text-amber-400/80" aria-label="Requiere sesión">◇</span>{/if}
          {/if}
        </a>
      {/if}
    {/each}
  </nav>

  <div class="space-y-2 border-t border-white/5 p-2">
    <button
      type="button"
      class="flex w-full items-center justify-center gap-2 rounded-xl px-2 py-2 text-xs text-slate-500 transition hover:bg-white/5 hover:text-slate-200"
      on:click={toggleCollapsed}
      title={collapsed ? 'Expandir menú' : 'Colapsar menú'}
    >
      <svg class="h-4 w-4 transition-transform {collapsed ? 'rotate-180' : ''}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M11 19l-7-7 7-7m8 14l-7-7 7-7" />
      </svg>
      {#if !collapsed}<span>Colapsar</span>{/if}
    </button>
  </div>
</aside>
