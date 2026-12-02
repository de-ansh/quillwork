import path from "path"
import { fileURLToPath } from "url"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

const __dirname = path.dirname(fileURLToPath(import.meta.url))

export default defineConfig({
    plugins: [react()],
    resolve: { alias: { "@": path.resolve(__dirname, "src") } },
    server: {
        port: 5173,
        // One origin for the browser: /api goes to FastAPI, so the session cookie and the CSRF Origin check just work.
        // changeOrigin stays false so FastAPI sees Host localhost:5173 and builds OAuth redirects for this address.
        // 8010, not 8000: Quantara's backend uses 8000 on this machine. Override with VITE_API_PROXY.
        proxy: { "/api": { target: process.env.VITE_API_PROXY || "http://localhost:8010", changeOrigin: false } },
    },
})
