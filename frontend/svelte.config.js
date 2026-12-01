import adapter from '@sveltejs/adapter-static';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';

// BASE_PATH se usa solo en build: BASE_PATH=/app npm run build
// En dev se deja vacío para que las rutas sean /, /backbone, /olts, /tv/*, etc.
const base = (process.env.BASE_PATH || '').replace(/\/$/, '');

const scriptPreprocess = vitePreprocess({ script: true, style: false });
const stylePreprocess = vitePreprocess({ script: false, style: true });

/** @type {import('@sveltejs/kit').Config} */
const config = {
  // LayerChart publica estilos propios en @layer base/components; Tailwind 3 exige que
  // @tailwind base esté presente en el mismo archivo, así que no preprocesamos su CSS.
  preprocess: {
    ...scriptPreprocess,
    style: (input) =>
      String(input.filename ?? '').includes('node_modules/layerchart')
        ? { code: input.content, map: null }
        : stylePreprocess.style(input)
  },
  kit: {
    adapter: adapter({
      pages: 'build',
      assets: 'build',
      fallback: 'index.html',
      precompress: false,
      strict: true
    }),
    paths: { base }
  }
};

export default config;
