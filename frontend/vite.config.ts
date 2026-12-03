import tailwind from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  base: "/workspace-app/",
  plugins: [react(), tailwind()],
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/login": "http://127.0.0.1:8000",
      "/signup": "http://127.0.0.1:8000",
      "/workspace/new": "http://127.0.0.1:8000",
      "/leads": "http://127.0.0.1:8000",
      "/logout": "http://127.0.0.1:8000",
      "/auth": "http://127.0.0.1:8000",
      "/invitation": "http://127.0.0.1:8000",
      "/static": "http://127.0.0.1:8000",
    },
  },
});
