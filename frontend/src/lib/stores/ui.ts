import { writable } from 'svelte/store';

export interface Toast {
  id: number;
  kind: 'info' | 'success' | 'error';
  message: string;
}

let nextId = 1;

export const toasts = writable<Toast[]>([]);

export function toast(message: string, kind: Toast['kind'] = 'info'): void {
  const id = nextId++;
  toasts.update((items) => [...items.slice(-3), { id, kind, message: message.slice(0, 200) }]);
  setTimeout(() => dismiss(id), 5000);
}

export function dismiss(id: number): void {
  toasts.update((items) => items.filter((item) => item.id !== id));
}
