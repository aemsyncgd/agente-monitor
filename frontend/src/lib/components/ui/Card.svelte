<script lang="ts">
  export let title = '';
  export let subtitle = '';
  export let padded = true;
</script>

<section class="panel min-w-0 overflow-hidden">
  {#if title}
    <header class="panel-header">
      <div class="min-w-0">
        <h2 class="panel-title truncate">{title}</h2>
        {#if subtitle}<p class="mt-0.5 truncate text-xs text-surface-500">{subtitle}</p>{/if}
      </div>
      <slot name="actions" />
    </header>
  {/if}
  <div class={padded ? 'p-4' : ''}>
    <slot />
  </div>
</section>
