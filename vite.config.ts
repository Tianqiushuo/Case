import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  base: '/case/',
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api/cases': {
        target: 'http://127.0.0.1:8001',
        changeOrigin: true,
      },
      '/api/taxonomy': {
        target: 'http://127.0.0.1:8001',
        changeOrigin: true,
      },
    },
  },
})
