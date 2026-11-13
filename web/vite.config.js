import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

const apiOrigin = process.env.ZHIDAO_DEV_API_ORIGIN || 'http://localhost:8000'
const proxy = {
  '/api': { target: apiOrigin, changeOrigin: true },
}

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy,
  },
  preview: {
    host: '127.0.0.1',
    port: 4173,
    strictPort: true,
    proxy,
  },
})
