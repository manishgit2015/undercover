# Tech stack

- `backend/`: FastAPI, with SQLAlchemy Core on Supabase's Postgres, or on SQLite for the tests. Every API operation has an `operation_id`, a one-line docstring and no optional inputs. Paying a claim is a separate operation that takes the amount.
- `agent/`: a queue agent on LangChain's `create_agent`, with its model-call limit and retry middleware, and a claim agent that's a LangGraph graph, with our own tools and no other agent framework. The graph saves its progress with LangGraph's Postgres checkpointer. A claim agent works one claim, from an entry point that takes a claim id and a thread id. It reaches claims, the wording, the manual and its instructions only through the backend's API. It uses `deepseek/deepseek-v4.1-flash` with low reasoning effort by default, or the model in the environment variable `MODEL_NAME` if set, such as `openrouter/free`.
  The agent's code has four parts: the tools (`tools.py`), the graph and what it saves (`graph.py`, `checkpoints.py`), tracing (`tracing.py`), and what runs it (`main.py`, with the command in `__main__.py` and, in FastAPI, the service that picks up signed-off claims in `service.py`).
- `dashboard/`: React, Vite and TypeScript.
- `e2e/`: Playwright tests.
- `data/`: the business data the backend starts from. The agent never sees `data/evals/`, which holds the answer key.

Python 3.12 with uv, all in the root `pyproject.toml`. Node 26. The OpenRouter key is `OPENROUTER_API_KEY` in `.env`.
