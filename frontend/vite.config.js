import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true
      },
      '/socket.io': {
        target: 'http://localhost:8000',
        ws: true,
        changeOrigin: true
      }
    }
  },
  // Clear cache on build issues (helps with Windows permission errors)
  clearScreen: false,
  optimizeDeps: {
    force: false // Set to true if you need to force re-optimization
  }
})
