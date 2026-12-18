<script lang="ts">
  /** Renderizador genérico de pantallas TV (spec §8): rejilla de `screen.columns`
   *  columnas donde cada celda dibuja su widget con `TvWidgetContent`. Es
   *  presentacional y autónomo: el diseñador lo usa en la vista previa y
   *  `/tv/s/<id>` lo monta a pantalla completa. */
  import type { TvScreen } from '$lib/types/tv-screens';
  import TvWidgetContent from './TvWidgetContent.svelte';

  export let screen: TvScreen;
  /** En vista previa se desactiva la interacción y se marca con marco punteado. */
  export let preview = false;

  const ROW_HEIGHT = 56;
</script>

<div
  class="grid gap-1 {preview ? 'pointer-events-none rounded-xl outline-2 outline-dashed outline-sky-400/40' : ''}"
  style="grid-template-columns: repeat({screen.columns}, minmax(0,1fr)); grid-auto-rows: {ROW_HEIGHT}px;"
>
  {#each screen.widgets as widget (widget.id)}
    <div
      class="min-w-0 overflow-hidden"
      style="grid-column: {widget.layout.x + 1} / span {widget.layout.w}; grid-row: {widget.layout.y + 1} / span {widget.layout.h};"
    >
      <TvWidgetContent {widget} rowHeight={ROW_HEIGHT} />
    </div>
  {:else}
    <p class="col-span-full m-auto text-sm text-surface-500">Pantalla sin widgets</p>
  {/each}
</div>
