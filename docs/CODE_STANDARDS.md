# Code standards

1. Keep it simple, do not overcomplicate.
2. Comments only when necessary.
3. Be concise: a short README and no emojis.
4. IMPORTANT: avoid overly defensive code. Handle exceptions only when necessary.
5. Use uv: ALWAYS `uv run`, NEVER `python3`.
6. TypeScript: strict mode, never `any`.
7. The claim agent calls the backend only through `agent/tools.py`, and the improver only through `agent/improver_client.py`. The dashboard calls it only through `api.ts`, and Supabase only through `auth.ts`.
8. Each outside service is called from one module, with its address read once from the environment.
9. Write an agent's instructions as goals and the facts it needs, not as steps. A recipe is data, and may be steps.
