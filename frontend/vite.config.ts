import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { readFileSync } from 'node:fs'
import type { Plugin } from 'vite'

// Voice detection (Silero) runs in the browser and loads these files from /vad/.
const VAD_FILES: Record<string, string> = {
  'vad.worklet.bundle.min.js': 'node_modules/@ricky0123/vad-web/dist/vad.worklet.bundle.min.js',
  'silero_vad_v5.onnx': 'node_modules/@ricky0123/vad-web/dist/silero_vad_v5.onnx',
  'ort-wasm-simd-threaded.mjs': 'node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.mjs',
  'ort-wasm-simd-threaded.wasm': 'node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.wasm',
}
const VAD_TYPES: Record<string, string> = { js: 'text/javascript', mjs: 'text/javascript', wasm: 'application/wasm', onnx: 'application/octet-stream' }
const read = (name: string) => readFileSync(new URL(VAD_FILES[name], import.meta.url))

function voiceAssets(): Plugin {
  return {
    name: 'voice-assets',
    configureServer(server) {
      server.middlewares.use('/vad/', (req, res, next) => {
        const name = (req.url || '').split('?')[0].replace(/^\//, '')
        if (!(name in VAD_FILES)) return next()
        res.setHeader('Content-Type', VAD_TYPES[name.split('.').pop()!])
        res.end(read(name))
      })
    },
    generateBundle() {
      for (const name of Object.keys(VAD_FILES)) this.emitFile({ type: 'asset', fileName: `vad/${name}`, source: read(name) })
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), voiceAssets()],
  server: {
    // Keep the browser's Host header (changeOrigin: false) so the backend's same-origin
    // check sees the address you actually opened; the string shorthand rewrites it and
    // every sign-in fails with "Cross-site requests are not allowed".
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false },
      '/health': { target: 'http://127.0.0.1:8000', changeOrigin: false },
    },
    // Phone access: Tailscale (https://<laptop>.<tailnet>.ts.net) or the laptop's Wi-Fi IP (IPs are always allowed); see docs/PHONE_SETUP.md.
    allowedHosts: ['.ts.net'],
  },
})
