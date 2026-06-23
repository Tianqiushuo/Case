import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  base: '/case/',
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      // ?????/sf/api -> dw_api /api???? strip /sf ??????
      '/sf/api': {
        target: 'http://127.0.0.1:8001',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/sf/, ''),
      },
    },
  },
})
