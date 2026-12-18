<script lang="ts">
  import { onMount } from 'svelte';
  import { get } from 'svelte/store';
  import Badge from '$lib/components/ui/Badge.svelte';
  import TvCanvas from './TvCanvas.svelte';
  import TvWidgetEditor from './TvWidgetEditor.svelte';
  import TvScreenView from '$lib/components/tv/TvScreenView.svelte';
  import type { TvWidget, TvWidgetKind } from '$lib/types/tv-screens';
  import { catalogFor } from '$lib/config/tv-widgets';
  import { removeWidget } from '$lib/config/tv-screen-ops';
  import { snapshot } from '$lib/stores/snapshot';
  import { dashboardConfig } from '$lib/stores/config';
  import {
    tvScreens,
    tvScreensState,
    loadTvScreens,
    createScreen,
    duplicateScreen,
    removeScreen,
    restoreTemplates,
    persistTvScreens,
    applyWidgetChange
  } from '$lib/stores/tv-screens';

  let activeId: string | null = null;
  let newName = '';
  let saving = false;
  let showInput = false;
  let showPreview = false;
  let nameInput: HTMLInputElement | null = null;
  // Estado del lienzo: filtro de la paleta y widget seleccionado.
  let selectedKind: TvWidgetKind = 'kpi';
  let selectedId: string | null = null;

  // Solo tipos con entradas en el catálogo: `status` no tiene items todavía
  // (Fase 2) y presentar la opción dejaría la paleta vacía.
  const KIND_OPTIONS = (
    [
      { value: 'kpi', label: 'KPI' },
      { value: 'series', label: 'Series' },
      { value: 'table', label: 'Tablas' },
      { value: 'health-ring', label: 'Anillo de salud' },
      { value: 'status', label: 'Estado' },
      { value: 'sparkline', label: 'Sparkline' },
      { value: 'text', label: 'Texto' }
    ] as Array<{ value: TvWidgetKind; label: string }>
  ).filter((option) => catalogFor(option.value).length > 0);

  function kindOf(value: string): TvWidgetKind {
    return (KIND_OPTIONS.some((option) => option.value === value) ? value : 'kpi') as TvWidgetKind;
  }

  $: screens = $tvScreens;
  $: activeScreen = screens.find((screen) => screen.id === activeId) ?? null;
  // Widget seleccionado en el lienzo: alimenta el editor del panel derecho.
  $: selectedWidget = activeScreen?.widgets.find((widget) => widget.id === selectedId) ?? null;
  // Cambiar de pantalla (o quedarse sin ella) descarta la selección de widget:
  // los ids de widget no se comparten entre pantallas.
  let lastActiveId: string | null = null;
  $: if (activeId !== lastActiveId) {
    lastActiveId = activeId;
    selectedId = null;
  }
  // El input de alta recibe el foco en cuanto aparece.
  $: if (showInput && nameInput) nameInput.focus();

  onMount(() => {
    void loadTvScreens()
      .then(() => {
        activeId = get(tvScreens)[0]?.id ?? null;
      })
      .catch(() => {}); // el fallo ya quedó visible en tvScreensState
  });

  function startCreate(): void {
    newName = '';
    showInput = true;
  }

  function cancelCreate(): void {
    showInput = false;
    newName = '';
  }

  function confirmCreate(): void {
    const name = newName.trim();
    if (!name) return;
    createScreen(name);
    // createScreen añade al final: la pantalla nueva queda seleccionada.
    const list = get(tvScreens);
    activeId = list[list.length - 1]?.id ?? null;
    cancelCreate();
  }

  function duplicateActive(): void {
    if (!activeId) return;
    duplicateScreen(activeId);
    // El clon se añade al final y pasa a ser la pantalla activa.
    const list = get(tvScreens);
    activeId = list[list.length - 1]?.id ?? null;
  }

  function deleteActive(): void {
    // Las plantillas builtin no se eliminan; el botón ya está deshabilitado.
    if (!activeId || activeScreen?.builtin) return;
    removeScreen(activeId);
    activeId = get(tvScreens)[0]?.id ?? null;
  }

  function removeSelected(): void {
    if (!activeId || !activeScreen || !selectedId) return;
    applyWidgetChange(activeId, removeWidget(activeScreen, selectedId));
    selectedId = null;
  }

  /** Aplica el widget que emite el editor reemplazándolo íntegro por id: el
   *  merge superficial de `updateWidget` restauraría claves viejas
   *  (deviceId/interfaceName/params) que `normalizeBinding` ya descartó. */
  function applyWidgetEdit(next: TvWidget): void {
    if (!activeId || !activeScreen) return;
    applyWidgetChange(activeId, {
      // Igual que `touch` en tv-screen-ops: la edición actualiza `updatedAt`.
      ...activeScreen,
      updatedAt: new Date().toISOString(),
      widgets: activeScreen.widgets.map((w) => (w.id === next.id ? next : w))
    });
  }

  async function save(): Promise<void> {
    saving = true;
    try {
      await persistTvScreens();
    } finally {
      saving = false;
    }
  }
</script>

<div class="space-y-3">
  <div class="flex flex-wrap items-center justify-between gap-2">
    <div class="flex flex-wrap items-center gap-2">
      {#if showInput}
        <input
          class="input w-56"
          placeholder="Nombre de la pantalla"
          aria-label="Nombre de la nueva pantalla"
          bind:value={newName}
          bind:this={nameInput}
          on:keydown={(event) => {
            if (event.key === 'Enter') confirmCreate();
            if (event.key === 'Escape') cancelCreate();
          }}
        />
        <button class="btn btn-primary text-xs" type="button" disabled={!newName.trim()} on:click={confirmCreate}>
          Crear
        </button>
        <button class="btn text-xs" type="button" on:click={cancelCreate}>Cancelar</button>
      {:else}
        <button class="btn btn-primary text-xs" type="button" on:click={startCreate}>Agregar pantalla</button>
      {/if}
      <button class="btn text-xs" type="button" disabled={!activeScreen} on:click={duplicateActive}>Duplicar</button>
      <button
        class="btn btn-danger text-xs"
        type="button"
        disabled={!activeScreen || activeScreen.builtin}
        title={activeScreen?.builtin ? 'Las plantillas integradas no se pueden eliminar' : ''}
        on:click={deleteActive}
      >
        Eliminar
      </button>
      <button class="btn text-xs" type="button" on:click={restoreTemplates}>Restaurar plantillas</button>
    </div>
    <div class="flex items-center gap-2">
      {#if $tvScreensState.error}<span class="text-xs text-crit">{$tvScreensState.error}</span>{/if}
      <button
        class="btn text-xs"
        type="button"
        disabled={!activeScreen}
        on:click={() => (showPreview = true)}
      >
        Vista previa
      </button>
      <button
        class="btn btn-primary text-xs"
        type="button"
        disabled={$tvScreensState.saving || saving}
        on:click={() => void save()}
      >
        {$tvScreensState.saving || saving ? 'Guardando…' : 'Guardar'}
      </button>
    </div>
  </div>

  <div class="flex min-h-[280px] gap-3">
    <div class="w-60 shrink-0 space-y-1 overflow-y-auto">
      {#if $tvScreensState.loading}
        <p class="p-2 text-sm text-surface-500">—</p>
      {:else}
        {#each screens as screen (screen.id)}
          <button
            type="button"
            class="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm transition {screen.id ===
            activeId
              ? 'bg-sky-400/10 text-white ring-1 ring-sky-400/30'
              : 'text-surface-300 hover:bg-white/5'}"
            on:click={() => (activeId = screen.id)}
          >
            <span class="min-w-0 flex-1 truncate">{screen.name}</span>
            {#if screen.builtin}<Badge tone="info" label="plantilla" />{/if}
            <span class="shrink-0 text-[10px] tabular-nums text-surface-500">{screen.widgets.length}</span>
          </button>
        {:else}
          <p class="p-2 text-xs text-surface-500">Sin pantallas: agrega una o restaura las plantillas.</p>
        {/each}
      {/if}
    </div>

    <div class="panel flex min-w-0 flex-1 flex-col p-4">
      {#if $tvScreensState.loading}
        <span class="m-auto text-sm text-surface-500">—</span>
      {:else if activeScreen}
        <div class="flex min-w-0 flex-1 flex-col gap-3">
          <div class="flex flex-wrap items-center gap-2">
            <label class="label" for="tv-widget-kind">Tipo de widget</label>
            <select
              id="tv-widget-kind"
              class="input w-44"
              aria-label="Tipo de widget para filtrar la paleta"
              value={selectedKind}
              on:change={(event) => (selectedKind = kindOf(event.currentTarget.value))}
            >
              {#each KIND_OPTIONS as option (option.value)}
                <option value={option.value}>{option.label}</option>
              {/each}
            </select>
            {#if selectedId}
              <button class="btn btn-danger text-xs" type="button" on:click={removeSelected}>
                Quitar widget
              </button>
            {/if}
          </div>
          <TvCanvas
            screen={activeScreen}
            palette={catalogFor(selectedKind)}
            {selectedId}
            onSelect={(id) => (selectedId = id)}
            onChange={(next) => {
              if (activeId) applyWidgetChange(activeId, next);
            }}
          />
        </div>
      {:else}
        <p class="m-auto text-sm text-surface-500">Selecciona una pantalla de la lista</p>
      {/if}
    </div>

    {#if activeScreen && selectedWidget}
      <div class="w-80 shrink-0 overflow-y-auto">
        <TvWidgetEditor
          widget={selectedWidget}
          columns={activeScreen.columns}
          devices={$snapshot.devices}
          series={$snapshot.series}
          interfaces={$dashboardConfig.legacyTv?.selected_interfaces ?? []}
          onChange={applyWidgetEdit}
        />
      </div>
    {/if}
  </div>
</div>

{#if showPreview && activeScreen}
  <div
    class="fixed inset-0 z-50 flex flex-col gap-3 overflow-auto bg-black/80 p-6"
    role="dialog"
    aria-modal="true"
    aria-label="Vista previa de {activeScreen.name}"
    tabindex="-1"
    on:click|self={() => (showPreview = false)}
    on:keydown={(event) => {
      if (event.key === 'Escape') showPreview = false;
    }}
  >
    <div class="flex items-center justify-between">
      <p class="text-sm font-semibold uppercase tracking-[0.2em] text-sky-300">Vista previa · {activeScreen.name}</p>
      <button class="btn text-xs" type="button" on:click={() => (showPreview = false)}>Cerrar</button>
    </div>
    <div class="rounded-xl bg-[#050913] p-4">
      <TvScreenView screen={activeScreen} preview />
    </div>
  </div>
{/if}
