import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: process.env.ZHIDAO_DEV_API_ORIGIN || 'http://localhost:8000', changeOrigin: true },
    },
  },
})
