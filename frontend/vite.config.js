import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/admin/': 'http://127.0.0.1:8000', '/static/': 'http://127.0.0.1:8000', '/api/feeds/': { target: 'http://127.0.0.1:8000', changeOrigin: true }, '/api/reports/': { target: 'http://127.0.0.1:8000', changeOrigin: true }, '/api/gauge/': { target: 'http://127.0.0.1:8000', changeOrigin: true } } },
})
