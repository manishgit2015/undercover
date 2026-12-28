import { defineConfig } from "@playwright/test";

// The tests run their own backend and dashboard, on their own ports and
// database, so they never touch the servers started by `npm run dev`. Stand-ins
// take the place of the agent's service, Supabase Auth and the judge.
const signIn = "http://127.0.0.1:8005";
const judge = "http://127.0.0.1:8006";

export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  use: { baseURL: "http://localhost:5174" },
  webServer: [
    {
      command:
        "uv run -m backend.seed && uv run -m uvicorn backend.main:app --port 8001",
      url: "http://127.0.0.1:8001/api/health",
      env: {
        UNDERCOVER_DB: "e2e/undercover.db",
        DATABASE_URL: "",
        UNDERCOVER_AGENT: "http://127.0.0.1:8003",
        VITE_SUPABASE_URL: signIn,
        UNDERCOVER_JUDGE: judge,
        OPENROUTER_API_KEY: "test-key",
        MODEL_NAME: "",
      },
    },
    {
      command: "node e2e/judge-stand-in.ts",
      url: judge,
    },
    {
      command: "node e2e/agent-stand-in.ts",
      url: "http://127.0.0.1:8003",
    },
    {
      command: "node e2e/auth-stand-in.ts",
      url: `${signIn}/auth/v1/.well-known/jwks.json`,
    },
    {
      command: "npx vite dashboard --mode e2e --port 5174 --strictPort",
      url: "http://localhost:5174",
      env: {
        UNDERCOVER_API: "http://127.0.0.1:8001",
        VITE_SUPABASE_URL: signIn,
        VITE_SUPABASE_PUBLISHABLE_KEY: "test-key",
      },
    },
  ],
});
