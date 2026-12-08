import { defineConfig } from 'vite';

// network.json is imported by src/main.js, so re-running build.py hot-reloads the page.
export default defineConfig({
  base: './',
  server: { port: 8000, open: false },
  build: { outDir: 'dist' },
});
