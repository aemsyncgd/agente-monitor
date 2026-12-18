<script lang="ts">
  import { dashboardConfig, schedulePersist, updateWidget } from '$lib/stores/config';
  import type { ViewKey, WidgetType } from '$lib/types';

  const views: ViewKey[] = ['home', 'backbone', 'olts', 'tv/backbone', 'tv/olts'];
  const types: WidgetType[] = ['metric', 'chart', 'table', 'status', 'gauge'];

  function typeOf(value: string): WidgetType {
    return (types as string[]).includes(value) ? (value as WidgetType) : 'metric';
  }

  function toggleView(id: string, current: ViewKey[], view: ViewKey, checked: boolean): void {
    const views = checked
      ? Array.from(new Set([...current, view]))
      : current.filter((item) => item !== view);
    updateWidget(id, { views });
    schedulePersist();
  }
</script>

<div class="space-y-2">
  {#each $dashboardConfig.widgets as widget (widget.id)}
    <div class="rounded-lg border border-surface-700/70 bg-surface-850/50 p-3">
      <div class="flex flex-wrap items-center gap-3">
        <label class="flex items-center gap-2 text-xs text-surface-300">
          <input
            type="checkbox"
            class="h-4 w-4 accent-blue-500"
            checked={widget.visible}
            on:change={(event) => {
              updateWidget(widget.id, { visible: event.currentTarget.checked });
              schedulePersist();
            }}
          />
          Visible
        </label>
        <label class="flex items-center gap-2 text-xs text-surface-300">
          <input
            type="checkbox"
            class="h-4 w-4 accent-blue-500"
            checked={widget.enabled}
            on:change={(event) => {
              updateWidget(widget.id, { enabled: event.currentTarget.checked });
              schedulePersist();
            }}
          />
          Habilitado
        </label>
        <input
          class="input max-w-[220px] flex-1"
          value={widget.label}
          aria-label="Etiqueta del widget"
          on:change={(event) => {
            updateWidget(widget.id, { label: event.currentTarget.value });
            schedulePersist();
          }}
        />
        <select
          class="input max-w-[130px]"
          aria-label="Tipo de widget"
          value={widget.type}
          on:change={(event) => {
            updateWidget(widget.id, { type: typeOf(event.currentTarget.value) });
            schedulePersist();
          }}
        >
          {#each types as type}<option value={type}>{type}</option>{/each}
        </select>
        <input
          class="input w-20"
          type="number"
          min="0"
          max="999"
          value={widget.order}
          aria-label="Orden"
          on:change={(event) => {
            updateWidget(widget.id, { order: Number(event.currentTarget.value) });
            schedulePersist();
          }}
        />
        <input
          class="h-8 w-8 rounded border border-surface-700 bg-transparent p-0.5"
          type="color"
          value={widget.color}
          aria-label="Color del widget"
          on:change={(event) => {
            updateWidget(widget.id, { color: event.currentTarget.value });
            schedulePersist();
          }}
        />
      </div>

      <div class="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-surface-800 pt-2">
        <span class="label">Vistas</span>
        {#each views as view}
          <label class="flex items-center gap-1.5 text-[11px] text-surface-400">
            <input
              type="checkbox"
              class="h-3.5 w-3.5 accent-blue-500"
              checked={widget.views.includes(view)}
              on:change={(event) => toggleView(widget.id, widget.views, view, event.currentTarget.checked)}
            />
            {view}
          </label>
        {/each}
        <span class="ml-auto truncate font-mono text-[10px] text-surface-600">{widget.key}</span>
      </div>
    </div>
  {/each}
</div>
