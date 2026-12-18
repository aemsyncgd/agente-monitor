<script lang="ts">
  import type { TableColumn } from '$lib/types/table';
  import { statusLabel } from './tv-utils';

  export let title: string;
  export let columns: TableColumn[] = [];
  export let rows: Array<Record<string, unknown>> = [];
  export let statusKey = '';
  export let accent = '#60a5fa';

  function cell(row: Record<string, unknown>, column: TableColumn): string {
    if (column.render) return column.render(row);
    const value = row[column.key];
    return value === undefined || value === null || value === '' ? '—' : String(value);
  }

  function isStatus(column: TableColumn): boolean {
    return statusKey !== '' && column.key === statusKey;
  }

  function statusTone(value: string): string {
    if (value === 'ok' || value === 'online') return 'text-emerald-300 bg-emerald-400/10 ring-emerald-400/20';
    if (value === 'warning' || value === 'degraded') return 'text-amber-300 bg-amber-400/10 ring-amber-400/20';
    if (value === 'critical' || value === 'offline') return 'text-rose-300 bg-rose-400/10 ring-rose-400/20';
    return 'text-slate-300 bg-white/5 ring-white/10';
  }
</script>

<section class="flex min-h-0 min-w-0 flex-col overflow-hidden rounded-2xl border border-white/[0.07] bg-[#0a1020]/80">
  <header class="flex shrink-0 items-center justify-between gap-3 border-b border-white/[0.06] px-5 py-3">
    <div class="flex items-center gap-2.5">
      <span class="h-4 w-1 rounded-full" style="background: {accent}"></span>
      <h2 class="text-xs font-semibold uppercase tracking-[0.2em] text-slate-300">{title}</h2>
    </div>
    <span class="tabular text-[11px] text-slate-500">{rows.length} registros</span>
  </header>
  <div class="min-h-0 flex-1 overflow-hidden">
    <table class="w-full border-collapse text-left text-[13px]">
      <thead class="sticky top-0 z-10 bg-[#0b1222]">
        <tr class="text-[10px] uppercase tracking-[0.16em] text-slate-500">
          {#each columns as column}
            <th class="whitespace-nowrap px-4 py-2 font-semibold" class:text-right={column.align === 'right'}>{column.label}</th>
          {/each}
        </tr>
      </thead>
      <tbody>
        {#each rows as row, index (String(row.id ?? index))}
          <tr class="border-t border-white/[0.04] odd:bg-white/[0.012] transition-colors hover:bg-white/[0.035]">
            {#each columns as column}
              {#if isStatus(column)}
                {@const raw = String(row[column.key] ?? '')}
                <td class="whitespace-nowrap px-4 py-2">
                  <span class="inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 {statusTone(raw)}">
                    {statusLabel(raw)}
                  </span>
                </td>
              {:else}
                <td
                  class="max-w-[320px] truncate px-4 py-2 text-slate-300 {column.mono ? 'font-mono tabular' : ''}"
                  class:text-right={column.align === 'right'}
                  class:font-semibold={column.key === columns[0]?.key}
                  class:text-white={column.key === columns[0]?.key}
                  title={cell(row, column)}
                >
                  {cell(row, column)}
                </td>
              {/if}
            {/each}
          </tr>
        {/each}
        {#if rows.length === 0}
          <tr><td class="px-5 py-8 text-center text-xs text-slate-500" colspan={columns.length}>Sin registros disponibles</td></tr>
        {/if}
      </tbody>
    </table>
  </div>
</section>
