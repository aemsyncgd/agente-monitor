<script lang="ts">
  import { saveNodeRecord } from '$lib/api/deviceAdmin';
  import { toast } from '$lib/stores/ui';
  import type { NodeInfo, NodeFormValues } from '$lib/types';

  export let node: NodeInfo | null = null;
  export let onClose: () => void = () => {};
  export let onSaved: () => void = () => {};

  let form: NodeFormValues = {
    name: node?.name ?? '',
    description: node?.description ?? '',
    interval_seconds: node?.intervalSeconds ?? 60
  };
  let saving = false;

  async function save(): Promise<void> {
    if (!form.name.trim() || form.interval_seconds < 10 || form.interval_seconds > 3600) {
      toast('El nombre es obligatorio y el intervalo debe estar entre 10 y 3600 segundos.', 'error');
      return;
    }
    saving = true;
    try {
      await saveNodeRecord(form, node?.name ?? '');
      toast(node ? 'Nodo actualizado' : 'Nodo creado', 'success');
      onSaved();
    } catch (error) {
      toast(`No se pudo guardar el nodo: ${error instanceof Error ? error.message : String(error)}`, 'error');
    } finally {
      saving = false;
    }
  }
</script>

<div class="fixed inset-0 z-50 flex items-center justify-center p-4" role="presentation">
  <button
    type="button"
    class="absolute inset-0 cursor-default bg-black/70 backdrop-blur-sm"
    aria-label="Cerrar formulario de nodo"
    on:click={onClose}
  ></button>
  <form
    class="relative w-full max-w-lg rounded-2xl border border-white/10 bg-[#0b1120] shadow-2xl"
    on:submit|preventDefault={save}
  >
    <header class="flex items-center justify-between gap-4 border-b border-white/10 px-5 py-4">
      <div>
        <h2 class="text-base font-semibold text-white">{node ? 'Editar' : 'Nuevo'} nodo</h2>
        <p class="text-xs text-surface-400">Configuración de sondeo del nodo.</p>
      </div>
      <button
        type="button"
        class="shrink-0 rounded-lg border border-white/10 px-2.5 py-1 text-xs text-surface-400 transition hover:bg-white/10 hover:text-white"
        on:click={onClose}
        aria-label="Cerrar"
      >✕</button>
    </header>

    <div class="space-y-4 px-5 py-4">
      <label class="block">
        <span class="label">Nombre</span>
        <input
          class="input mt-1"
          bind:value={form.name}
          disabled={Boolean(node)}
          placeholder="N1"
          required
        />
      </label>
      <label class="block">
        <span class="label">Descripción</span>
        <input class="input mt-1" bind:value={form.description} placeholder="Nodo principal" />
      </label>
      <label class="block">
        <span class="label">Intervalo de sondeo (segundos)</span>
        <input
          class="input mt-1"
          type="number"
          min="10"
          max="3600"
          bind:value={form.interval_seconds}
          required
        />
      </label>
    </div>

    <footer class="flex justify-end gap-2 border-t border-white/10 px-5 py-3">
      <button type="button" class="btn" on:click={onClose}>Cancelar</button>
      <button type="submit" class="btn btn-primary" disabled={saving}>
        {saving ? 'Guardando…' : 'Guardar'}
      </button>
    </footer>
  </form>
</div>
