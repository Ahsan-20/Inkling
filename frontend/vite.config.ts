import path from "node:path";
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const backendHttp = env.VITE_BACKEND_URL || "http://localhost:8000";
  const backendWs   = backendHttp.replace(/^http/, "ws");

  return {
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: {
        "@": path.resolve(__dirname, "./src"),
      },
    },
    server: {
      port: Number(env.VITE_PORT) || 5173,
      proxy: {
        "/api":    backendHttp,
        "/ws":     { target: backendWs, ws: true },
        "/health": backendHttp,
      },
    },
  };
});
