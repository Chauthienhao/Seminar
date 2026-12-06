import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Proxy dùng chung cho dev và preview: trình duyệt chỉ gọi cùng origin.
const proxy = {
  '/api': {
    target: 'http://127.0.0.1:8000',
    changeOrigin: true,
    ws: true,
  },
  '/uploads': {
    target: 'http://127.0.0.1:8000',
    changeOrigin: true,
  },
  // Link TTS cũ vẫn đi qua API có giới hạn đầu vào và số request.
  '/tts': {
    target: 'http://127.0.0.1:8000',
    changeOrigin: true,
    rewrite: (path) => path.replace(/^\/tts/, '/api/tts'),
  },
}

const allowedHosts = ['.ts.net']

export default defineConfig({
  plugins: [react()],
  server: {
    // Tailscale Funnel chuyển tiếp vào IPv4 loopback.
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    allowedHosts,
    proxy,
  },
  preview: {
    host: '127.0.0.1',
    port: 4173,
    strictPort: true,
    allowedHosts,
    proxy,
  },
})
