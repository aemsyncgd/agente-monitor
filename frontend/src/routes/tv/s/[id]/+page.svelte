<script lang="ts">
  import { onMount, onDestroy } from 'svelte';
  import { browser } from '$app/environment';
  import { page } from '$app/stores';
  import TvFrame from '$lib/components/layout/TvFrame.svelte';
  import TvScreenView from '$lib/components/tv/TvScreenView.svelte';
  import { fetchTvTokens } from '$lib/api/endpoints';
  import { consumeRoomTokenFromUrl } from '$lib/auth/session';
  import { canAccessTvScreen } from '$lib/auth/permissions';
  import { loadTvScreens, tvScreens, tvScreensState } from '$lib/stores/tv-screens';
  import { dashboardConfig } from '$lib/stores/config';
  import { setPollingOverride } from '$lib/stores/snapshot';
  import type { TvTokenInfo } from '$lib/types';

  let tokens: TvTokenInfo[] = [];
  let tokensReady = false;
  // El token llega por query (?tv_token= / ?room_key=): se instala en
  // sessionStorage en onMount; como `getTvToken` no es reactivo, se guarda en
  // estado local para que el gate se re-evalúe cuando aparezca.
  let tokenValue: string | null = null;

  $: screenId = $page.params.id ?? '';
  $: screen = $tvScreens.find((candidate) => candidate.id === screenId) ?? null;
  $: authorized = screen !== null && canAccessTvScreen(tokenValue, tokens, screenId);

  onMount(() => {
    tokenValue = consumeRoomTokenFromUrl();
    void loadTvScreens().catch(() => {}); // el fallo ya quedó visible en tvScreensState
    void (async () => {
      try {
        tokens = (await fetchTvTokens()).data;
      } catch {
        tokens = []; // sin tokens cargados, solo demo o pantalla inexistente
      } finally {
        tokensReady = true;
      }
    })();
  });

  // El intervalo de esta pantalla manda sobre el del layout /tv (config global).
  $: if (browser && tokensReady && screen && authorized) {
    setPollingOverride(screen.refreshSeconds ?? $dashboardConfig.tv.refreshSeconds);
  }

  onDestroy(() => {
    if (browser) setPollingOverride(null);
  });
</script>

{#if $tvScreensState.loading || !tokensReady}
  <p class="m-auto p-10 text-sm text-surface-500">—</p>
{:else if !screen}
  <div class="m-auto p-10 text-center">
    <p class="text-lg text-slate-300">Pantalla no encontrada</p>
    <a class="mt-2 inline-block text-sm text-sky-400 underline" href="/config">Volver a Configuración</a>
  </div>
{:else if !authorized}
  <p class="m-auto p-10 text-lg text-slate-300">Sin acceso a esta pantalla</p>
{:else if screen}
  <TvFrame view="Pantalla personalizada" heading={screen.name} subheading="Pantalla de sala · solo lectura">
    <TvScreenView {screen} />
  </TvFrame>
{/if}
