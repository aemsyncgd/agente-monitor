import { readable } from 'svelte/store';
import { browser } from '$app/environment';
import { getSession, initSession, subscribeSession } from '$lib/auth/session';
import type { SessionInfo } from '$lib/types';

export interface AuthState {
  session: SessionInfo;
  issue: number | null;
}

let started = false;

export function startAuth(): void {
  if (!started && browser) {
    started = true;
    initSession();
  }
}

export const auth = readable<AuthState>({ session: getSession(), issue: null }, (set) =>
  subscribeSession((session, issue) => set({ session, issue }))
);
