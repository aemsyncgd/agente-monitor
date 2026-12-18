<script lang="ts">
  import EmptyState from './EmptyState.svelte';
  import type { TableColumn as Column } from '$lib/types/table';

  export let columns: Column[] = [];
  export let rows: Array<Record<string, unknown>> = [];
  export let pageSize = 12;
  export let statusKey = '';
  export let emptyText = 'Sin registros para los filtros actuales.';

  let query = '';
  let sortKey = '';
  let sortAscending = true;
  let page = 0;

  $: filtered = !query
    ? rows
    : rows.filter((row) =>
        columns.some((column) => String(row[column.key] ?? '').toLowerCase().includes(query.toLowerCase()))
      );
  $: sorted = sortKey
    ? [...filtered].sort((a, b) => {
        const left = String(a[sortKey] ?? '');
        const right = String(b[sortKey] ?? '');
        const comparison = left.localeCompare(right, undefined, { numeric: true });
        return sortAscending ? comparison : -comparison;
      })
    : filtered;
  $: pageCount = Math.max(1, Math.ceil(sorted.length / pageSize));
  $: if (page >= pageCount) page = pageCount - 1;
  $: visible = sorted.slice(page * pageSize, (page + 1) * pageSize);

  function toggleSort(key: string): void {
    if (sortKey === key) sortAscending = !sortAscending;
    else {
      sortKey = key;
      sortAscending = true;
    }
  }

  function cell(row: Record<string, unknown>, column: Column): string {
    if (column.render) return column.render(row);
    const value = row[column.key];
    return value === undefined || value === null || value === '' ? '—' : String(value);
  }

  function tone(row: Record<string, unknown>): string {
    if (!statusKey) return 'text-surface-300';
    const value = String(row[statusKey] ?? '').toLowerCase();
    if (['ok', 'online', 'up', 'critical', 'down', 'offline'].includes(value)) {
      if (['ok', 'online', 'up'].includes(value)) return 'text-ok';
      if (value === 'offline') return 'text-surface-500';
      return 'text-crit';
    }
    if (['warning', 'degraded'].includes(value)) return 'text-warn';
    return 'text-surface-300';
  }
</script>

<div class="min-w-0">
  <div class="mb-3 flex items-center justify-between gap-3">
    <input class="input max-w-xs" type="search" placeholder="Filtrar filas…" bind:value={query} aria-label="Filtrar filas" />
    <span class="shrink-0 text-xs tabular text-surface-500">{sorted.length} registros</span>
  </div>

  {#if visible.length === 0}
    <EmptyState title="Sin resultados" detail={emptyText} />
  {:else}
    <div class="overflow-x-auto">
      <table class="w-full min-w-[560px] border-collapse text-sm">
        <thead>
          <tr class="border-b border-surface-700/70 text-left">
            {#each columns as column}
              <th
                class="whitespace-nowrap px-2 py-2 text-[11px] font-semibold uppercase tracking-wider text-surface-400"
                style={column.width ? `width:${column.width}` : ''}
                class:text-right={column.align === 'right'}
                class:text-center={column.align === 'center'}
              >
                <button type="button" class="hover:text-surface-200" on:click={() => toggleSort(column.key)}>
                  {column.label}{sortKey === column.key ? (sortAscending ? ' ↑' : ' ↓') : ''}
                </button>
              </th>
            {/each}
          </tr>
        </thead>
        <tbody>
          {#each visible as row, index (String(row.id ?? index))}
            <tr class="border-b border-surface-800/70 last:border-0 hover:bg-surface-800/40">
              {#each columns as column}
                <td
                  class="whitespace-nowrap px-2 py-2 {column.mono ? 'font-mono text-xs' : ''} {tone(row)}"
                  class:text-right={column.align === 'right'}
                  class:text-center={column.align === 'center'}
                >
                  {cell(row, column)}
                </td>
              {/each}
            </tr>
          {/each}
        </tbody>
      </table>
    </div>

    {#if pageCount > 1}
      <div class="mt-3 flex items-center justify-end gap-2 text-xs text-surface-400">
        <button class="btn px-2 py-1" type="button" disabled={page === 0} on:click={() => (page -= 1)}>Anterior</button>
        <span class="tabular">{page + 1} / {pageCount}</span>
        <button class="btn px-2 py-1" type="button" disabled={page >= pageCount - 1} on:click={() => (page += 1)}>Siguiente</button>
      </div>
    {/if}
  {/if}
</div>
