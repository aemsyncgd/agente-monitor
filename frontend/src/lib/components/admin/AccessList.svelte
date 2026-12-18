<script lang="ts">
  import { onMount } from 'svelte';
  import Card from '../ui/Card.svelte';
  import Badge from '../ui/Badge.svelte';
  import { fetchAccessList, putAccessEntry } from '$lib/api/endpoints';
  import { toast } from '$lib/stores/ui';
  import type { AccessEntry } from '$lib/types';

  type AssignableRole = 'admin' | 'operator' | 'viewer';

  function roleOf(value: string): AssignableRole {
    return value === 'admin' || value === 'operator' ? value : 'viewer';
  }

  let entries: AccessEntry[] = [];
  let loading = true;
  let error = '';
  let demo = false;
  let email = '';
  let name = '';
  let role: AssignableRole = 'viewer';

  onMount(() => {
    void load();
  });

  async function load(): Promise<void> {
    loading = true;
    try {
      const result = await fetchAccessList();
      entries = result.data;
      demo = result.source === 'demo';
      error = '';
    } catch (err) {
      error = err instanceof Error ? err.message : 'No se pudo cargar la lista de accesos.';
    } finally {
      loading = false;
    }
  }

  async function change(entry: AccessEntry, patch: Partial<AccessEntry>): Promise<void> {
    const next = { ...entry, ...patch };
    entries = entries.map((item) => (item.email === entry.email ? next : item));
    try {
      const source = await putAccessEntry(next);
      toast(`${next.email} actualizado${source === 'demo' ? ' (demo local)' : ''}`, 'success');
    } catch (err) {
      toast(err instanceof Error ? err.message : 'No se pudo guardar el acceso.', 'error');
      void load();
    }
  }

  async function add(): Promise<void> {
    if (!email.includes('@')) {
      toast('Introduce un correo válido.', 'error');
      return;
    }
    const entry: AccessEntry = {
      email: email.trim().toLowerCase(),
      name: name.trim() || undefined,
      role,
      enabled: true,
      createdAt: new Date().toISOString()
    };
    entries = [...entries.filter((item) => item.email !== entry.email), entry];
    email = '';
    name = '';
    try {
      const source = await putAccessEntry(entry);
      toast(`Acceso creado${source === 'demo' ? ' (demo local)' : ''}`, 'success');
    } catch (err) {
      toast(err instanceof Error ? err.message : 'No se pudo crear el acceso.', 'error');
      void load();
    }
  }

  async function remove(entry: AccessEntry): Promise<void> {
    entries = entries.filter((item) => item.email !== entry.email);
    try {
      await putAccessEntry(entry, true);
      toast('Acceso eliminado', 'success');
    } catch (err) {
      toast(err instanceof Error ? err.message : 'No se pudo eliminar el acceso.', 'error');
      void load();
    }
  }
</script>

<Card title="Usuarios permitidos" subtitle="La autoridad es el backend: esta tabla solo gestiona la lista">
  {#if demo}<div class="mb-3"><Badge tone="warn" label="Lista demo local" /></div>{/if}
  {#if error}<p class="mb-3 text-xs text-crit">{error}</p>{/if}

  <div class="mb-4 grid gap-2 sm:grid-cols-[2fr,1.5fr,1fr,auto]">
    <input class="input" type="email" placeholder="correo@dominio.com" bind:value={email} aria-label="Correo del usuario" />
    <input class="input" placeholder="Nombre (opcional)" bind:value={name} aria-label="Nombre del usuario" />
    <select class="input" bind:value={role} aria-label="Rol">
      <option value="viewer">visor</option>
      <option value="operator">operador</option>
      <option value="admin">admin</option>
    </select>
    <button class="btn btn-primary" type="button" on:click={() => void add()}>Añadir</button>
  </div>

  {#if loading}
    <p class="text-sm text-surface-400">Cargando accesos…</p>
  {:else if entries.length === 0}
    <p class="text-sm text-surface-400">No hay usuarios en la lista permitida.</p>
  {:else}
    <div class="overflow-x-auto">
      <table class="w-full min-w-[640px] border-collapse text-sm">
        <thead>
          <tr class="border-b border-surface-700 text-left text-[11px] uppercase tracking-wider text-surface-400">
            <th class="px-2 py-2">Usuario</th>
            <th class="px-2 py-2">Rol</th>
            <th class="px-2 py-2">Activo</th>
            <th class="px-2 py-2">Último ingreso</th>
            <th class="px-2 py-2"></th>
          </tr>
        </thead>
        <tbody>
          {#each entries as entry (entry.email)}
            <tr class="border-b border-surface-800/70 last:border-0">
              <td class="px-2 py-2">
                <p class="font-medium text-surface-200">{entry.name ?? entry.email}</p>
                <p class="text-xs text-surface-500">{entry.email}</p>
              </td>
              <td class="px-2 py-2">
                <select
                  class="input max-w-[130px] py-1"
                  value={entry.role}
                  aria-label={`Rol de ${entry.email}`}
                  on:change={(event) => void change(entry, { role: roleOf(event.currentTarget.value) })}
                >
                  <option value="viewer">visor</option>
                  <option value="operator">operador</option>
                  <option value="admin">admin</option>
                </select>
              </td>
              <td class="px-2 py-2">
                <input
                  type="checkbox"
                  class="h-4 w-4 accent-blue-500"
                  checked={entry.enabled}
                  aria-label={`Habilitar ${entry.email}`}
                  on:change={(event) => void change(entry, { enabled: event.currentTarget.checked })}
                />
              </td>
              <td class="px-2 py-2 text-xs text-surface-500">{entry.lastLogin ? new Date(entry.lastLogin).toLocaleString() : '—'}</td>
              <td class="px-2 py-2 text-right">
                <button class="btn btn-danger px-2 py-1 text-xs" type="button" on:click={() => void remove(entry)}>Eliminar</button>
              </td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
  {/if}
</Card>
