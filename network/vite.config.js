import { defineConfig } from 'vite';
export default defineConfig({
  base: './',
  server: { port: 8000, open: false },
  build: { outDir: 'dist' },
});
