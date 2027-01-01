import react from '@vitejs/plugin-react'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'

export default defineConfig(({ mode }) => {
  // The empty prefix loads API_PROXY_TARGET for this file only. Browser code still sees VITE_ names only.
  const env = loadEnv(mode, process.cwd(), '')

  return {
    plugins: [react()],
    server: {
      host: '127.0.0.1',
      port: 5173,
      strictPort: true,
      // Vite otherwise lets pages of other local servers read the answers of the API.
      cors: false,
      // The browser talks to one address. The development server passes /api on to Python.
      proxy: { '/api': env.API_PROXY_TARGET || 'http://127.0.0.1:8001' },
    },
    test: {
      environment: 'jsdom',
      include: ['tests/**/*.test.{js,jsx}'],
      setupFiles: ['tests/setup.js'],
    },
  }
})
