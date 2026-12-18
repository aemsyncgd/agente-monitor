import { get, writable, type Writable } from 'svelte/store';
import type { TvScreen } from '$lib/types/tv-screens';
import { cloneScreen, defaultScreen } from '$lib/config/tv-widgets';
import { deleteScreen, restoreBuiltins } from '$lib/config/tv-screen-ops';
import { fetchTvScreens, saveTvScreens } from '$lib/api/endpoints';
import { friendly } from '$lib/stores/config';

/** Estado local de las pantallas TV; la persistencia va contra /api/tv/screens. */
export const tvScreens: Writable<TvScreen[]> = writable([]);

/** Estado de carga/guardado visible para la UI (mismo patrón que `stores/config.ts`):
 *  la persistencia se traga los fallos a propósito, así que la UI muestra `error`. */
export const tvScreensState: Writable<{ loading: boolean; saving: boolean; error: string | null }> =
  writable({ loading: false, saving: false, error: null });

const TV_SCREENS_VERSION = 1;

/** Contador monotónico de guardados; solo se adopta la respuesta del último. */
let saveSeq = 0;

/** Carga el documento del backend y llena el store. El error queda expuesto en
 *  `tvScreensState` y se re-lanza para que el llamador decida qué hacer. */
export async function loadTvScreens(): Promise<void> {
  tvScreensState.update((state) => ({ ...state, loading: true, error: null }));
  try {
    const doc = await fetchTvScreens();
    tvScreens.set(doc.screens);
  } catch (error) {
    tvScreensState.update((state) => ({ ...state, error: friendly(error) }));
    throw error;
  } finally {
    tvScreensState.update((state) => ({ ...state, loading: false }));
  }
}

/** Guarda las pantallas actuales y adopta el documento canónico del backend.
 *  Resuelve siempre: sin backend (modo demo) los cambios permanecen solo en este
 *  navegador y el fallo queda visible para la UI en `tvScreensState.error`. */
export async function persistTvScreens(): Promise<void> {
  const seq = ++saveSeq;
  tvScreensState.update((state) => ({ ...state, saving: true, error: null }));
  try {
    const doc = await saveTvScreens({
      version: TV_SCREENS_VERSION,
      screens: get(tvScreens),
      updatedAt: new Date().toISOString()
    });
    // Si llegó otra petición después, esta respuesta está obsoleta: no adoptar.
    if (seq === saveSeq) tvScreens.set(doc.screens);
  } catch (error) {
    tvScreensState.update((state) => ({ ...state, error: friendly(error) }));
  } finally {
    tvScreensState.update((state) => ({ ...state, saving: false }));
  }
}

/** Aplica una operación y persiste justo después. */
function commit(screens: TvScreen[]): void {
  tvScreens.set(screens);
  void persistTvScreens();
}

/** Crea una pantalla editable vacía con id único. */
export function createScreen(name: string): void {
  const screens = get(tvScreens);
  commit([...screens, defaultScreen(name, screens)]);
}

/** Duplica una pantalla con ids nuevos, sin `builtin`. */
export function duplicateScreen(id: string): void {
  const screens = get(tvScreens);
  const screen = screens.find((item) => item.id === id);
  if (!screen) return;
  commit([...screens, cloneScreen(screen, screens)]);
}

/** Elimina una pantalla; las plantillas builtin se conservan. */
export function removeScreen(id: string): void {
  const screens = get(tvScreens);
  const next = deleteScreen(screens, id);
  if (next === screens) return;
  commit(next);
}

/** Reinserta las plantillas builtin que falten. */
export function restoreTemplates(): void {
  const screens = get(tvScreens);
  const next = restoreBuiltins(screens);
  if (next === screens) return;
  commit(next);
}

/** Reemplaza una pantalla con la versión ya operada por el editor. */
export function applyWidgetChange(screenId: string, next: TvScreen): void {
  commit(get(tvScreens).map((screen) => (screen.id === screenId ? next : screen)));
}
