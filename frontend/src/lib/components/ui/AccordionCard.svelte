<script lang="ts">
  import { slide } from 'svelte/transition';

  export let title = '';
  export let subtitle = '';
  export let open = false;
  export let onToggle: () => void = () => {};
</script>

<section class="panel min-w-0 overflow-hidden">
  <button
    type="button"
    class="panel-header w-full text-left transition-colors hover:bg-surface-800/60"
    aria-expanded={open}
    on:click={onToggle}
  >
    <span class="min-w-0 flex-1">
      <span class="panel-title block truncate">{title}</span>
      {#if subtitle}<span class="mt-0.5 block truncate text-xs text-surface-500">{subtitle}</span>{/if}
    </span>
    <svg
      class="shrink-0 text-surface-400 transition-transform duration-200"
      class:rotate-180={open}
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      aria-hidden="true"
    >
      <path d="m6 9 6 6 6-6" />
    </svg>
  </button>

  {#if open}
    <div class="p-4" transition:slide={{ duration: 180 }}>
      <slot />
    </div>
  {/if}
</section>
