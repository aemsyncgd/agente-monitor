/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ['./src/**/*.{html,js,svelte,ts}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        surface: {
          950: '#070b14',
          900: '#0b1220',
          850: '#101a2b',
          800: '#152135',
          700: '#1e2d45',
          600: '#2b3d57',
          500: '#4b5f7a',
          400: '#8296b0',
          300: '#b6c5d8',
          200: '#dbe5f1'
        },
        ok: '#34d399',
        warn: '#fbbf24',
        crit: '#f87171',
        info: '#60a5fa'
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace']
      },
      boxShadow: {
        panel: '0 12px 32px rgba(0, 0, 0, 0.28)'
      }
    }
  },
  plugins: []
};
