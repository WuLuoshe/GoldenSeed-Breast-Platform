import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
export default defineConfig(({ command }) => ({
  plugins: [react()],
  // Keep linked node_modules assets under the worktree's Vite serving root.
  resolve: { preserveSymlinks: command === 'serve' },
  server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy: { '/v1': 'http://127.0.0.1:8000', '/api/patient': 'http://127.0.0.1:8000' } },
  preview: { proxy: { '/v1': 'http://127.0.0.1:8000', '/api/patient': 'http://127.0.0.1:8000' } },
  build: { rollupOptions: { output: { manualChunks: { react: ['react', 'react-dom', 'react-dom/client', 'react-router-dom'] } } } }
}))

