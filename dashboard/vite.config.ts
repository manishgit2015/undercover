import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// `npm run dev` reads .env from the repo's root. The unit and the end-to-end tests
// run in modes of their own, and never read it.
export default defineConfig(({ mode }) => ({
  envDir: mode === "development" ? ".." : false,
  plugins: [react()],
  server: {
    proxy: { "/api": process.env.UNDERCOVER_API ?? "http://127.0.0.1:8000" },
  },
  test: {
    environment: "jsdom",
    env: {
      VITE_SUPABASE_URL: "http://auth.test",
      VITE_SUPABASE_PUBLISHABLE_KEY: "test-key",
    },
    setupFiles: ["src/setup.ts"],
    coverage: {
      include: ["src/**"],
      exclude: ["src/main.tsx"],
      thresholds: { statements: 80 },
    },
  },
}));
