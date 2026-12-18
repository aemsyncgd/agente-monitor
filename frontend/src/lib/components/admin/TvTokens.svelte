<script lang="ts">
  import { onMount } from 'svelte';
  import Card from '../ui/Card.svelte';
  import Badge from '../ui/Badge.svelte';
  import { fetchTvScreens, fetchTvTokens, generateTvToken, putTvToken } from '$lib/api/endpoints';
  import { toast } from '$lib/stores/ui';
  import type { TvScreen } from '$lib/types/tv-screens';
  import type { TvTokenInfo } from '$lib/types';

  let tokens: TvTokenInfo[] = [];
  let screens: TvScreen[] = [];
  let loading = true;
  let error = '';
  let demo = false;
  let label = '';
  let view: string = 'all';

  onMount(() => {
    void load();
  });

  async function load(): Promise<void> {
    loading = true;
    try {
      const result = await fetchTvTokens();
      tokens = result.data;
      demo = result.source === 'demo';
      error = '';
    } catch (err) {
      error = err instanceof Error ? err.message : 'No se pudo cargar los tokens de sala.';
    } finally {
      loading = false;
    }
    // Las pantallas alimentan el selector de alcance; si falla la carga, el
    // selector sigue ofreciendo las opciones legacy.
    try {
      screens = (await fetchTvScreens()).screens;
    } catch {
      screens = [];
    }
  }

  async function create(): Promise<void> {
    try {
      const token = await generateTvToken(label.trim() || 'Pantalla de sala', view);
      tokens = [...tokens.filter((item) => item.id !== token.id), token];
      label = '';
      toast(`Token creado${token.tokenPrefix.startsWith('tv_demo') ? ' (demo)' : ''}`, 'success');
    } catch (err) {
      toast(err instanceof Error ? err.message : 'No se pudo generar el token.', 'error');
    }
  }

  async function revoke(token: TvTokenInfo): Promise<void> {
    tokens = tokens.map((item) => (item.id === token.id ? { ...item, revoked: true } : item));
    try {
      await putTvToken(token, true);
      toast('Token revocado', 'success');
    } catch (err) {
      toast(err instanceof Error ? err.message : 'No se pudo revocar el token.', 'error');
      void load();
    }
  }
</script>

<Card title="Tokens de pantallas TV" subtitle="Credenciales de solo lectura para las pantallas de sala (/tv/s/<id>)">
  {#if demo}<div class="mb-3"><Badge tone="warn" label="Tokens demo locales" /></div>{/if}
  {#if error}<p class="mb-3 text-xs text-crit">{error}</p>{/if}

  <div class="mb-4 grid gap-2 sm:grid-cols-[2fr,1fr,auto]">
    <input class="input" placeholder="Etiqueta de la pantalla" bind:value={label} aria-label="Etiqueta del token" />
    <select class="input" bind:value={view} aria-label="Vista permitida">
      <option value="all">Todas</option>
      <option value="backbone">Solo backbone</option>
      <option value="olts">Solo OLTs</option>
      {#each screens as screen (screen.id)}
        <option value={screen.id}>{screen.name}</option>
      {/each}
    </select>
    <button class="btn btn-primary" type="button" on:click={() => void create()}>Generar</button>
  </div>
  <p class="mb-4 text-xs text-surface-500">
    El valor completo del token solo se entrega una vez desde el backend. Aquí se muestra únicamente el prefijo; nunca se almacena en variables
    <code class="text-surface-300">PUBLIC_*</code>.
  </p>

  {#if loading}
    <p class="text-sm text-surface-400">Cargando tokens…</p>
  {:else if tokens.length === 0}
    <p class="text-sm text-surface-400">No hay tokens configurados.</p>
  {:else}
    <div class="overflow-x-auto">
      <table class="w-full min-w-[560px] border-collapse text-sm">
        <thead>
          <tr class="border-b border-surface-700 text-left text-[11px] uppercase tracking-wider text-surface-400">
            <th class="px-2 py-2">Pantalla</th>
            <th class="px-2 py-2">Prefijo</th>
            <th class="px-2 py-2">Vista</th>
            <th class="px-2 py-2">Estado</th>
            <th class="px-2 py-2"></th>
          </tr>
        </thead>
        <tbody>
          {#each tokens as token (token.id)}
            <tr class="border-b border-surface-800/70 last:border-0">
              <td class="px-2 py-2 text-surface-200">{token.label}</td>
              <td class="px-2 py-2 font-mono text-xs text-surface-400">{token.tokenPrefix}</td>
              <td class="px-2 py-2 text-surface-400">{token.view}</td>
              <td class="px-2 py-2">
                <Badge tone={token.revoked ? 'crit' : 'ok'} label={token.revoked ? 'revocado' : 'activo'} />
              </td>
              <td class="px-2 py-2 text-right">
                <button class="btn btn-danger px-2 py-1 text-xs" type="button" disabled={token.revoked} on:click={() => void revoke(token)}>
                  Revocar
                </button>
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {/if}
</Card>
