import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    allowedHosts: true,
    // HMR must use the browser-visible host/port (nginx's port 80),
    // not the container-internal port, otherwise WebSocket fails.
    hmr: {
      clientPort: 80,       // port the browser connects to (nginx)
      path: "/vite-hmr",    // matches the nginx location block
    },
    proxy: {
      "/api": {
        target: "http://api:8000",
        changeOrigin: true,
      },
    },
  },
});
