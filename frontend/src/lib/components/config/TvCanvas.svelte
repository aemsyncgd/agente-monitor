<script lang="ts">
  import type { TvScreen, TvWidget, TvWidgetKind } from '$lib/types/tv-screens';
  import type { TvCatalogEntry } from '$lib/config/tv-widgets';
  import { TV_CATALOG, defaultWidget } from '$lib/config/tv-widgets';
  import { addWidget, firstFreeCell, moveWidget, resizeWidget } from '$lib/config/tv-screen-ops';
  import TvWidgetContent from '$lib/components/tv/TvWidgetContent.svelte';

  /** Lienzo del diseñador (spec §9): paleta arrastrable, rejilla CSS Grid de
   *  `screen.columns` columnas, mover arrastrando y redimensionar tirando el
   *  tirador. Cada celda dibuja el contenido REAL del widget (mismo renderer
   *  que la TV): configurar tipo/origen o cambiar tamaño se ve al instante.
   *  Sin librerías: eventos nativos. */

  export let screen: TvScreen;
  export let palette: TvCatalogEntry[];
  export let selectedId: string | null = null;
  export let onSelect: (id: string | null) => void = () => {};
  export let onChange: (next: TvScreen) => void = () => {};

  /** Altura fija de cada fila de la rejilla; es también la constante que usa
   *  `cellAt` para traducir el puntero a celda (misma cifra que el estilo). */
  const ROW_HEIGHT = 56;
  /** Tope de filas por widget: suficiente para tablas largas sin romper la rejilla. */
  const MAX_ROWS = 24;

  const KIND_LABELS: Record<TvWidgetKind, string> = {
    kpi: 'KPI',
    series: 'Series',
    table: 'Tablas',
    'health-ring': 'Anillo de salud',
    status: 'Estado',
    sparkline: 'Sparkline',
    text: 'Texto'
  };

  const ADD_TYPE = 'application/x-tv-widget';
  const MOVE_TYPE = 'application/x-tv-widget-move';

  let gridEl: HTMLDivElement | null = null;

  $: groups = groupByKind(palette);

  /** Agrupa la paleta por renderizador conservando el orden de aparición. */
  function groupByKind(
    entries: TvCatalogEntry[]
  ): Array<{ kind: TvWidgetKind; entries: TvCatalogEntry[] }> {
    const order: TvWidgetKind[] = [];
    const byKind = new Map<TvWidgetKind, TvCatalogEntry[]>();
    for (const entry of entries) {
      const list = byKind.get(entry.kind);
      if (list) list.push(entry);
      else {
        byKind.set(entry.kind, [entry]);
        order.push(entry.kind);
      }
    }
    return order.map((kind) => ({ kind, entries: byKind.get(kind) ?? [] }));
  }

  /** Drag de paleta: la clave `kind|source|item` identifica la entrada sin
   *  ambigüedad dentro de TV_CATALOG (`item` solo se repite entre tipos). */
  function startAdd(event: DragEvent, entry: TvCatalogEntry): void {
    if (!event.dataTransfer) return;
    event.dataTransfer.setData(ADD_TYPE, `${entry.kind}|${entry.source}|${entry.item}`);
    event.dataTransfer.effectAllowed = 'copy';
  }

  /** Drag de un widget existente: viaja su `id` para moverlo en el lienzo. */
  function startMove(event: DragEvent, widget: TvWidget): void {
    if (!event.dataTransfer) return;
    event.dataTransfer.setData(MOVE_TYPE, widget.id);
    event.dataTransfer.effectAllowed = 'move';
  }

  function allowDrop(event: DragEvent): void {
    if (!event.dataTransfer) return;
    event.dataTransfer.dropEffect = event.dataTransfer.types.includes(MOVE_TYPE) ? 'move' : 'copy';
  }

  /** Resuelve la entrada del catálogo desde el payload del drag; acepta también
   *  un `item` a secas como clave de reserva. */
  function resolveEntry(payload: string): TvCatalogEntry | null {
    if (!payload) return null;
    const [kind, source, item] = payload.split('|');
    if (kind && source && item) {
      return (
        TV_CATALOG.find(
          (entry) => entry.kind === kind && entry.source === source && entry.item === item
        ) ?? null
      );
    }
    return TV_CATALOG.find((entry) => entry.item === payload) ?? null;
  }

  /** Celda de la rejilla bajo el puntero, a partir de la geometría del lienzo. */
  function cellAt(clientX: number, clientY: number): { x: number; y: number } {
    if (!gridEl) return { x: 0, y: 0 };
    const rect = gridEl.getBoundingClientRect();
    const style = getComputedStyle(gridEl);
    const gapX = parseFloat(style.columnGap) || 0;
    const gapY = parseFloat(style.rowGap) || 0;
    const cellW = (rect.width - gapX * (screen.columns - 1)) / screen.columns;
    const x = Math.floor((clientX - rect.left) / (cellW + gapX));
    const y = Math.floor((clientY - rect.top) / (ROW_HEIGHT + gapY));
    return {
      x: Math.min(Math.max(x, 0), screen.columns - 1),
      y: Math.max(y, 0)
    };
  }

  function handleDrop(event: DragEvent): void {
    const transfer = event.dataTransfer;
    if (!transfer) return;
    event.preventDefault();
    const moveId = transfer.getData(MOVE_TYPE);
    if (moveId) {
      if (!screen.widgets.some((widget) => widget.id === moveId)) return;
      const cell = cellAt(event.clientX, event.clientY);
      onChange(moveWidget(screen, moveId, cell.x, cell.y));
      return;
    }
    const entry = resolveEntry(transfer.getData(ADD_TYPE));
    if (!entry) return;
    // Nunca w > screen.columns: el backend rechaza layouts con x negativo (PUT 422).
    const width = Math.min(Math.max(entry.defaultW, 1), screen.columns);
    const height = Math.max(entry.defaultH, 1);
    const cell = firstFreeCell(screen, width, height);
    const widget = defaultWidget({ ...entry, defaultW: width }, cell.x, cell.y);
    // `defaultWidget` deriva el id de la celda destino: si esa celda quedó libre
    // (el widget que la ocupaba se movió), otro arrastre repetiría el id, lo que
    // rompe el `each` con clave y hace que mover/redimensionar/borrar afecte a
    // ambas copias. Se sufija hasta que sea único contra `screen.widgets`.
    const taken = new Set(screen.widgets.map((item) => item.id));
    if (taken.has(widget.id)) {
      let suffix = 2;
      while (taken.has(`${widget.id}-${suffix}`)) suffix += 1;
      widget.id = `${widget.id}-${suffix}`;
    }
    onChange(addWidget(screen, widget));
  }

  /** Redimensionado por arrastre del tirador (pointer events, sin librerías):
   *  el arrastre se previsualiza en local y el cambio real se emite una sola
   *  vez en `pointerup` (un PUT por movimiento saturaría el backend). */
  let resizing: { id: string; startW: number; startH: number; clientX: number; clientY: number } | null = null;
  let previewSize: { w: number; h: number } | null = null;

  function sizeOf(widget: TvWidget): { w: number; h: number } {
    return resizing?.id === widget.id && previewSize ? previewSize : { w: widget.layout.w, h: widget.layout.h };
  }

  function startResize(event: PointerEvent, widget: TvWidget): void {
    if (resizing) return;
    event.preventDefault();
    event.stopPropagation();
    onSelect(widget.id);
    resizing = {
      id: widget.id,
      startW: widget.layout.w,
      startH: widget.layout.h,
      clientX: event.clientX,
      clientY: event.clientY
    };
    previewSize = { w: widget.layout.w, h: widget.layout.h };
    (event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
  }

  function moveResize(event: PointerEvent): void {
    if (!resizing || !gridEl) return;
    const rect = gridEl.getBoundingClientRect();
    const style = getComputedStyle(gridEl);
    const gapX = parseFloat(style.columnGap) || 0;
    const gapY = parseFloat(style.rowGap) || 0;
    const cellW = (rect.width - gapX * (screen.columns - 1)) / screen.columns;
    const deltaCols = Math.round((event.clientX - resizing.clientX + gapX) / (cellW + gapX));
    const deltaRows = Math.round((event.clientY - resizing.clientY + gapY) / (ROW_HEIGHT + gapY));
    previewSize = {
      // Nunca w > screen.columns: el backend rechaza layouts con x negativo (PUT 422).
      w: Math.min(Math.max(resizing.startW + deltaCols, 1), screen.columns),
      h: Math.min(Math.max(resizing.startH + deltaRows, 1), MAX_ROWS)
    };
  }

  function endResize(): void {
    if (!resizing || !previewSize) {
      resizing = null;
      previewSize = null;
      return;
    }
    const { id } = resizing;
    const { w, h } = previewSize;
    resizing = null;
    previewSize = null;
    if (screen.widgets.find((widget) => widget.id === id)) {
      onChange(resizeWidget(screen, id, w, h));
    }
  }
</script>

<div class="flex min-w-0 flex-1 gap-3">
  <aside class="max-h-[520px] w-52 shrink-0 space-y-3 overflow-y-auto" aria-label="Paleta de widgets">
    {#each groups as group (group.kind)}
      <div>
        <p class="label mb-1">{KIND_LABELS[group.kind]}</p>
        <div class="space-y-1">
          {#each group.entries as entry (entry.kind + '|' + entry.source + '|' + entry.item + '|' + entry.label)}
            <button
              type="button"
              draggable="true"
              class="w-full cursor-grab rounded-lg border border-surface-700 bg-surface-800 px-2.5 py-1.5 text-left text-xs text-surface-200 transition hover:border-sky-400/50 hover:bg-surface-700 active:cursor-grabbing"
              title="Arrastra al lienzo para agregarlo"
              on:dragstart={(event) => startAdd(event, entry)}
            >
              {entry.label}{entry.unit ? ` (${entry.unit})` : ''}
            </button>
          {/each}
        </div>
      </div>
    {:else}
      <p class="text-xs text-surface-500">Sin entradas en la paleta para este tipo.</p>
    {/each}
  </aside>

  <!-- svelte-ignore a11y_no_static_element_interactions a11y_click_events_have_key_events -->
  <!-- Clic en el fondo del lienzo deselecciona; los widgets cortan la propagación. -->
  <div
    class="relative max-h-[520px] min-h-[200px] min-w-0 flex-1 overflow-auto rounded-lg border border-surface-700/70 bg-surface-900/60 p-2"
    on:dragover|preventDefault={allowDrop}
    on:drop={handleDrop}
    on:click={() => onSelect(null)}
  >
    {#if screen.widgets.length === 0}
      <p class="pointer-events-none absolute inset-0 flex items-center justify-center text-sm text-surface-500">
        Arrastra un widget de la paleta para comenzar
      </p>
    {/if}
    <div
      bind:this={gridEl}
      class="grid gap-1"
      style="grid-template-columns: repeat({screen.columns}, minmax(0,1fr)); grid-auto-rows: {ROW_HEIGHT}px; min-height: {ROW_HEIGHT * 3}px;"
    >
      {#each screen.widgets as widget (widget.id)}
        <div
          role="button"
          tabindex="0"
          draggable="true"
          aria-label="{widget.title} ({widget.kind} · {widget.binding.item})"
          class="group relative cursor-grab overflow-hidden rounded-md border transition active:cursor-grabbing {widget.id ===
          selectedId
            ? 'border-sky-400/60 bg-sky-400/10 ring-1 ring-sky-400/40'
            : 'border-surface-700 bg-surface-800 hover:border-surface-500'}"
          style="grid-column: {widget.layout.x + 1} / span {sizeOf(widget).w}; grid-row: {widget.layout.y + 1} / span {sizeOf(widget).h};"
          on:dragstart={(event) => startMove(event, widget)}
          on:click|stopPropagation={() => onSelect(widget.id)}
          on:keydown={(event) => {
            if (event.key === 'Enter' || event.key === ' ') {
              event.preventDefault();
              onSelect(widget.id);
            }
          }}
        >
          <!-- Contenido real (mismo renderer que la TV): sin interacción para
            no pelear con el arrastre del lienzo. -->
          <div class="pointer-events-none h-full w-full">
            <TvWidgetContent {widget} rowHeight={ROW_HEIGHT} />
          </div>
          <!-- svelte-ignore a11y_no_static_element_interactions -->
          <!-- Tirador de redimensionado: arrastrar hacia la derecha/abajo agranda. -->
          <div
            class="absolute bottom-0 right-0 flex h-4 w-4 cursor-nwse-resize touch-none items-center justify-center rounded-tl-md bg-sky-400/30 text-[8px] leading-none text-sky-200 opacity-0 transition focus:opacity-100 group-hover:opacity-100"
            title="Arrastra para redimensionar (ancho y alto)"
            role="separator"
            aria-label="Redimensionar {widget.title}"
            on:pointerdown={(event) => startResize(event, widget)}
            on:pointermove={moveResize}
            on:pointerup={endResize}
            on:pointercancel={endResize}
          >
            ◢
          </div>
        </div>
      {/each}
    </div>
  </div>
</div>
