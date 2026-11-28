import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Dev: the backend runs on :8000; proxy API + PDF so the browser sees one origin (no CORS).
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
      '/static': 'http://localhost:8000',
    },
  },
})
