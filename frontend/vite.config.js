import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Vite 4 is pinned for Node 16 compatibility (Vite 5+ requires Node 18+).
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, host: true },
})
