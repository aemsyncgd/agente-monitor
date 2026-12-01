import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [sveltekit()],
  // Vite solo expone VITE_* por defecto; esta SPA usa PUBLIC_* (sin secretos).
  envPrefix: ['PUBLIC_', 'VITE_'],
  // LayerChart usa sintaxis de Svelte 5; se sirve como código fuente en dev en vez de prebundle.
  optimizeDeps: { exclude: ['layerchart'] },
  server: {
    // El build estático se genera dentro del proyecto; evitar recargas en bucle.
    watch: { ignored: ['**/build/**'] },
    // La SPA nueva vive en :5173 y el backend legacy en :8000. Proxear /api
    // evita CORS y permite PUBLIC_API_BASE_URL vacío (mismo origen).
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true }
    }
  },
  preview: {
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true }
    }
  },
  build: {
    // TV screens stay on for weeks: keep chunks small and cacheable.
    target: 'es2020',
    sourcemap: false
  }
});
