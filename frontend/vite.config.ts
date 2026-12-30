import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/discovery-api": {
        target: "http://127.0.0.1:8011",
        rewrite: (path) => path.replace(/^\/discovery-api/, ""),
      },
      "/messaging-api": {
        ws: true,
        target: "http://127.0.0.1:8012",
        rewrite: (path) => path.replace(/^\/messaging-api/, ""),
      },
      "/social-api": {
        target: "http://127.0.0.1:8013",
        rewrite: (path) => path.replace(/^\/social-api/, ""),
      },
      "/account-api": {
        target: "http://127.0.0.1:8010",
        rewrite: (path) => path.replace(/^\/account-api/, ""),
      },
    },
  },
});
