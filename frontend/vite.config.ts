import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': 'http://127.0.0.1:8000', '/health': 'http://127.0.0.1:8000' },
    // Phone access goes through Tailscale (https://<laptop>.<tailnet>.ts.net); see docs/PHONE_SETUP.md.
    allowedHosts: ['.ts.net'],
  },
})
