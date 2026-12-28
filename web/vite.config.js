import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// During development the website runs on http://localhost:5173 and forwards /api calls to the
// FastAPI backend on port 8000, so the browser never needs CORS for local work.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": "http://localhost:8000" },
  },
});
