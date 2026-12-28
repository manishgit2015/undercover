# Tech stack

- `backend/`: FastAPI, with SQLAlchemy Core on Supabase's Postgres, or on SQLite for the tests. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount. PyJWT checks the token of a signed-in handler (`auth.py`).
- `agent/`: a dispatcher and a claim agent, each a LangGraph graph, with our own tools and no other agent framework. The dispatcher has no model, and works up to 25 claims at once. The claim agent saves its progress with LangGraph's Postgres checkpointer. A claim agent works one claim, from an entry point that takes a claim id and a thread id. It reaches claims, the wording, the manual and its instructions only through the backend's API. It's built from a version of its configuration: its instructions, model and reasoning effort. Version 1 uses `openai/gpt-6-luna` with low reasoning effort. The environment variable `MODEL_NAME`, such as `openrouter/free`, replaces every version's model.
  The agent's code has five parts: the tools (`tools.py`), the graph and what it saves (`graph.py`, `checkpoints.py`), tracing (`tracing.py`), what runs a claim (`main.py`, with the command in `__main__.py`), and the dispatcher (`dispatcher.py`). The service in `service.py`, in FastAPI, starts dispatches and picks up signed-off claims, and `lock.py` keeps it to one run at a time.
- `dashboard/`: React, Vite and TypeScript. Handlers sign in through Supabase Auth, with `@supabase/supabase-js` in `auth.ts`.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key.

Python 3.12 with uv, all in the root `pyproject.toml`. Node 26. The OpenRouter key is `OPENROUTER_API_KEY` in `.env`, and signing in needs `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` there.
