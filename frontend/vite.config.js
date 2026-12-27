import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Proxy /api requests to FastAPI during local dev so cookies behave same-site.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
