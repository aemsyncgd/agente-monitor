/** Tailwind solo se aplica a la CSS de la app que declara @tailwind.
 *  Los estilos @layer de librerías externas (LayerChart) pasan sin procesar. */
const tailwindHooks = require('tailwindcss')().plugins;

module.exports = {
  plugins: [
    {
      postcssPlugin: 'tailwind-app-only',
      Once(root, helpers) {
        const declaresTailwind = root.nodes.some(
          (node) => node.type === 'atrule' && node.name === 'tailwind'
        );
        if (!declaresTailwind) return undefined;
        const from = String(root.source?.input?.file ?? '');
        if (!helpers.result.opts.from) helpers.result.opts.from = from;
        const result = helpers.result;
        if (!result.opts.from) result.opts.from = from;
        return Promise.all(tailwindHooks.map((hook) => hook(root, result)));
      }
    },
    require('autoprefixer')()
  ]
};
