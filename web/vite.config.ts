import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Dev server proxies the API to the FastAPI backend (port 8330).
// Prod: FastAPI serves web/dist at /.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8330', changeOrigin: true },
    },
  },
  build: { outDir: 'dist', sourcemap: false },
})