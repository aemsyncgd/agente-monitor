<script lang="ts">
  import { layoutTopology, statusMeta } from '$lib/devices/topology';
  import type { MapSelection, Topology } from '$lib/types';

  export let topology: Topology;
  export let selection: MapSelection | null = null;
  export let query = '';
  export let onSelect: (id: string) => void = () => {};
  export let onClear: () => void = () => {};

  let layout = layoutTopology(topology);
  let positions: Record<string, { x: number; y: number }> = { ...layout };
  let scale = 1;
  let drag: { id: string; x: number; y: number } | null = null;
  let showAffected = false;

  $: layout = layoutTopology(topology);
  $: positions = { ...layout };
  $: bounds = (() => {
    const pts = Object.values(layout);
    if (!pts.length) return { x: -900, y: -900, w: 1800, h: 1100 };
    const minX = Math.min(...pts.map((point) => point.x)) - 140;
    const maxX = Math.max(...pts.map((point) => point.x)) + 140;
    const minY = Math.min(...pts.map((point) => point.y)) - 100;
    const maxY = Math.max(...pts.map((point) => point.y)) + 130;
    return { x: minX, y: minY, w: maxX - minX, h: maxY - minY };
  })();
  $: if (selection?.node.id) showAffected = selection.showAffected;
  $: route = new Set(selection?.path.map((step) => step.id) ?? []);
  $: term = query.trim().toLowerCase();

  function starPoints(x: number, y: number, outer = 34, inner = 15, spikes = 8): string {
    const points: string[] = [];
    for (let index = 0; index < spikes * 2; index += 1) {
      const radius = index % 2 === 0 ? outer : inner;
      const angle = (Math.PI * index) / spikes - Math.PI / 2;
      points.push(`${(x + Math.cos(angle) * radius).toFixed(1)},${(y + Math.sin(angle) * radius).toFixed(1)}`);
    }
    return points.join(' ');
  }

  function isMatch(label: string, ip: string): boolean {
    return Boolean(term) && (label.toLowerCase().includes(term) || ip.toLowerCase().includes(term));
  }

  function opacity(id: string): number {
    if (!selection || route.size === 0) return 1;
    return route.has(id) ? 1 : 0.18;
  }

  function onPointerDown(event: PointerEvent, id: string): void {
    drag = { id, x: event.clientX, y: event.clientY };
    (event.currentTarget as Element).setPointerCapture?.(event.pointerId);
    event.stopPropagation();
  }

  function onPointerMove(event: PointerEvent): void {
    if (!drag) return;
    const dx = (event.clientX - drag.x) / scale;
    const dy = (event.clientY - drag.y) / scale;
    drag.x = event.clientX;
    drag.y = event.clientY;
    const current = positions[drag.id] ?? { x: 0, y: 0 };
    positions = { ...positions, [drag.id]: { x: current.x + dx, y: current.y + dy } };
  }

  function onPointerUp(): void {
    drag = null;
  }

  function onWheel(event: WheelEvent): void {
    scale = Math.min(2.5, Math.max(0.4, scale + (event.deltaY < 0 ? 0.1 : -0.1)));
  }
</script>

<div class="flex min-h-[560px] flex-col gap-4 lg:flex-row">
  <div class="panel relative min-w-0 flex-1 overflow-hidden">
    <svg
      class="h-[560px] w-full select-none"
      viewBox="{bounds.x} {bounds.y} {bounds.w} {bounds.h}"
      role="img"
      aria-label="Mapa de red de dispositivos"
      on:pointermove={onPointerMove}
      on:pointerup={onPointerUp}
      on:pointercancel={onPointerUp}
      on:wheel|preventDefault={onWheel}
    >
      <defs>
        <marker id="device-arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto" markerUnits="strokeWidth">
          <path d="M0,0 L0,6 L9,3 z" fill="#64748b"></path>
        </marker>
      </defs>
      <rect
        x={bounds.x}
        y={bounds.y}
        width={bounds.w}
        height={bounds.h}
        fill="transparent"
        role="presentation"
        aria-label="Fondo del mapa: doble clic para limpiar la selección"
        on:dblclick={onClear}
      />
      <g transform="scale({scale})">
        {#each topology.edges as edge (edge.from + '>' + edge.to)}
          {@const from = positions[edge.from] ?? { x: 0, y: 0 }}
          {@const to = positions[edge.to] ?? { x: 0, y: 0 }}
          <line
            x1={from.x}
            y1={from.y}
            x2={to.x}
            y2={to.y}
            stroke={edge.virtual ? '#64748b' : '#475569'}
            stroke-width={edge.virtual ? 2 : 2.5}
            stroke-dasharray={edge.virtual ? '8 6' : undefined}
            marker-end="url(#device-arrow)"
            opacity={!selection || (route.has(edge.from) && route.has(edge.to)) ? 0.9 : 0.18}
          />
        {/each}

        {#each topology.nodes as node (node.id)}
          {@const point = positions[node.id] ?? { x: 0, y: 0 }}
          {@const meta = statusMeta(node.status)}
          <g
            class="cursor-grab"
            opacity={opacity(node.id)}
            on:pointerdown={(event) => onPointerDown(event, node.id)}
            on:click|stopPropagation={() => onSelect(node.id)}
            on:keydown={(event) => {
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault();
                onSelect(node.id);
              }
            }}
            on:dblclick|stopPropagation
            role="button"
            tabindex="0"
            aria-label={node.label}
          >
            {#if node.type === 'core'}
              <polygon
                points={starPoints(point.x, point.y)}
                fill={meta[1]}
                stroke={meta[0]}
                stroke-width="2.5"
              />
            {:else}
              <circle
                cx={point.x}
                cy={point.y}
                r={node.type === 'external' ? 24 : 30}
                fill={meta[1]}
                stroke={isMatch(node.label, node.ip) ? '#60a5fa' : meta[0]}
                stroke-width={isMatch(node.label, node.ip) ? 5 : 2.5}
              />
            {/if}
            <text
              x={point.x}
              y={point.y + (node.type === 'core' ? 58 : 50)}
              text-anchor="middle"
              class="fill-slate-200 text-[15px] font-medium"
            >{node.label}</text>
            {#if node.ip}
              <text
                x={point.x}
                y={point.y + (node.type === 'core' ? 76 : 68)}
                text-anchor="middle"
                class="fill-slate-500 font-mono text-[12px]"
              >{node.ip}</text>
            {/if}
          </g>
        {/each}
      </g>
    </svg>
    <div class="pointer-events-none absolute bottom-3 left-3 rounded-lg border border-white/10 bg-[#0b1120]/85 px-3 py-2 text-[11px] text-surface-400">
      Arrastrá los equipos · scroll para zoom · doble clic en el fondo para limpiar · clic en un equipo para ver ruta al Core e impacto de falla
    </div>
  </div>

  <aside class="panel w-full shrink-0 overflow-hidden lg:w-80">
    <div class="panel-header"><span class="panel-title">Detalle del equipo</span></div>
    {#if !selection}
      <div class="p-4 text-sm text-surface-400">
        Seleccioná un equipo del mapa para ver su ruta al Core, métricas y el impacto de una falla.
      </div>
    {:else}
      <div class="space-y-4 p-4">
        <div>
          <div class="flex items-center justify-between gap-2">
            <h3 class="truncate text-base font-semibold text-white">{selection.node.label}</h3>
            <button type="button" class="btn !px-2 !py-0.5 !text-[11px]" on:click={onClear}>Limpiar</button>
          </div>
          <p class="mt-0.5 text-xs text-surface-500">
            {statusMeta(selection.node.status)[2]} · {selection.node.node || 'sin nodo'}
          </p>
        </div>

        {#if selection.metrics}
          <div class="grid grid-cols-2 gap-2">
            {#each Object.entries(selection.metrics) as [label, value]}
              <div class="rounded-lg border border-surface-700/70 bg-surface-850/60 px-2 py-1.5">
                <p class="text-[10px] uppercase tracking-wider text-surface-500">{label}</p>
                <p class="tabular text-sm font-semibold text-surface-100">{value}</p>
              </div>
            {/each}
          </div>
        {:else}
          <p class="text-xs text-surface-500">Sin métricas recientes para este equipo.</p>
        {/if}

        <div>
          <p class="label mb-1">Ruta al Core</p>
          <div class="flex flex-wrap items-center gap-1 text-xs">
            {#each selection.path as step, index}
              {#if index > 0}<span class="text-surface-500">→</span>{/if}
              <span class="rounded border border-surface-700 bg-surface-850 px-1.5 py-0.5 text-surface-200">
                {step.label}
              </span>
            {/each}
          </div>
        </div>

        <div class="rounded-lg border border-amber-500/20 bg-amber-500/[0.06] p-3">
          <p class="label mb-1 text-amber-300">Impacto de falla</p>
          <p class="text-xs leading-relaxed text-surface-300">{selection.impactText}</p>
        </div>

        <div>
          <button
            type="button"
            class="btn w-full !text-xs"
            on:click={() => (showAffected = !showAffected)}
          >
            Ver dispositivos afectados ({selection.affected.length})
          </button>
          {#if showAffected}
            <ul class="mt-2 max-h-40 space-y-1 overflow-y-auto text-xs">
              {#each selection.affected as affected (affected.id)}
                <li class="flex items-center justify-between gap-2 rounded border border-surface-700/60 px-2 py-1">
                  <span class="truncate text-surface-200">{affected.label}</span>
                  <span class="shrink-0 font-mono text-[10px] text-surface-500">{affected.ip || affected.type}</span>
                </li>
              {:else}
                <li class="text-surface-500">Ningún equipo depende de este nodo.</li>
              {/each}
            </ul>
          {/if}
        </div>
      </div>
    {/if}
  </aside>
</div>
