<script context="module" lang="ts">
  /** Pila de modales abiertos: sólo el último responde a Escape. */
  const openModals: symbol[] = [];
</script>

<script lang="ts">
  import { createEventDispatcher, onDestroy } from 'svelte';

  export let zClass = 'z-[70]';

  const dispatch = createEventDispatcher<{ close: void }>();
  const token = Symbol('device-detail-modal');

  function close(): void {
    dispatch('close');
  }

  function onKeydown(event: KeyboardEvent): void {
    if (event.key !== 'Escape' || openModals[openModals.length - 1] !== token) return;
    event.preventDefault();
    event.stopPropagation();
    close();
  }

  if (typeof window !== 'undefined') {
    openModals.push(token);
    window.addEventListener('keydown', onKeydown);
  }
  onDestroy(() => {
    const index = openModals.indexOf(token);
    if (index >= 0) openModals.splice(index, 1);
    if (typeof window !== 'undefined') window.removeEventListener('keydown', onKeydown);
  });
</script>

<div class="fixed inset-0 {zClass} flex items-center justify-center p-4" role="presentation">
  <button
    type="button"
    class="absolute inset-0 cursor-default bg-black/70 backdrop-blur-sm"
    aria-label="Cerrar detalle"
    on:click={close}
  ></button>
  <section
    class="relative flex max-h-[92vh] w-full max-w-6xl flex-col overflow-hidden rounded-2xl border border-white/10 bg-[#0b1120] shadow-2xl"
    role="dialog"
    aria-modal="true"
  >
    <header class="flex shrink-0 items-start justify-between gap-4 border-b border-white/10 px-5 py-4">
      <div class="min-w-0 flex-1"><slot name="header" /></div>
      <button
        type="button"
        class="shrink-0 rounded-lg border border-white/10 px-2.5 py-1 text-xs text-surface-400 transition hover:bg-white/10 hover:text-white"
        on:click={close}
        aria-label="Cerrar"
      >✕</button>
    </header>
    <div class="shrink-0 border-b border-white/5 bg-white/[0.02] px-5 py-3 text-xs text-surface-400">
      <slot name="meta" />
    </div>
    <div class="shrink-0 px-5 py-2">
      <slot name="toolbar" />
    </div>
    <div class="min-h-0 flex-1 overflow-auto px-5 pb-5">
      <slot />
    </div>
  </section>
</div>
