import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 草莓果实识别算法服务（FastAPI）默认监听 127.0.0.1:8000。
// 通过 Vite 代理转发，避免为后端额外添加 CORS 中间件。
const API_TARGET = process.env.STRAWBERRY_API_URL || 'http://127.0.0.1:8000'

const proxy = {
  '/api': { target: API_TARGET, changeOrigin: true },
  '/healthz': { target: API_TARGET, changeOrigin: true },
  '/debug': { target: API_TARGET, changeOrigin: true },
}

export default defineConfig({
  plugins: [react()],
  server: { proxy },
  preview: { proxy },
})