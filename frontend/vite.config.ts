import tailwind from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const backend = process.env.AGENCYFLOW_DEV_BACKEND ?? "http://127.0.0.1:8000";

export default defineConfig({
  base: "/workspace-app/",
  plugins: [react(), tailwind()],
  server: {
    proxy: {
      "/api": backend,
      "/login": backend,
      "/notifications": backend,
      "/signup": backend,
      "/workspace/new": backend,
      "/leads": backend,
      "/logout": backend,
      "/auth": backend,
      "/invitation": backend,
      "/static": backend,
    },
  },
});
