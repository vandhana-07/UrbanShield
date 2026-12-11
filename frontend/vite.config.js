import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  publicDir: mode === "pages" ? "public" : false,
  server: {
    proxy: {
      "/api": "http://127.0.0.1:5000",
    },
  },
}));
