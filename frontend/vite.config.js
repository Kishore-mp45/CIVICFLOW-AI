import path from 'node:path'
import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { loadEnv } from 'vite'
import { defineConfig } from 'vitest/config'

const frontendDir = path.dirname(fileURLToPath(import.meta.url))
// One .env file at the repository root is shared by the backend and the frontend.
const rootDir = path.resolve(frontendDir, '..')

export default defineConfig(({ mode }) => {
  // The empty prefix also loads variables that do not start with VITE_.
  // Those are used here only, and are never sent to the browser.
  const env = loadEnv(mode, rootDir, '')

  return {
    envDir: rootDir,
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: { '@': path.resolve(frontendDir, 'src') },
    },
    server: {
      port: 5173,
      strictPort: true, // the backend's ALLOWED_ORIGINS expects this port
      proxy: {
        // The browser only ever talks to this origin, so login cookies stay same-origin.
        '/api': { target: env.API_PROXY_TARGET || 'http://localhost:8000' },
      },
    },
    test: {
      environment: 'jsdom',
      globals: true,
      setupFiles: './src/test/setup.js',
      css: false,
    },
  }
})
