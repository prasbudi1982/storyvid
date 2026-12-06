import { defineConfig } from "vite";

// Semua permintaan /api diteruskan ke backend Flask (port 5050) lewat server Vite sendiri.
// Di Codespaces cukup port 5173 yang di-forward: tidak perlu forward port 5050, tidak ada CORS / login terpisah.
export default defineConfig({
  server: {
    host: true,
    allowedHosts: true,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:5050",
        changeOrigin: true,
        timeout: 600000,        // generate AI / video bisa lama
        proxyTimeout: 600000,
      },
    },
  },
});
