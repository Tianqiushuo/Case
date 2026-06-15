import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  base: '/case/',
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/sf/api/cases': {
        target: 'http://127.0.0.1:8002',
        changeOrigin: true,
      },
      '/sf/api/taxonomy': {
        target: 'http://127.0.0.1:8002',
        changeOrigin: true,
      },
    },
  },
})
