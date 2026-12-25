"""Rebuild the database from data/.

`npm run seed` rebuilds the one in .env, and `uv run -m backend.seed` the SQLite file.
"""

from pathlib import Path

from backend.database import engine, seed


def main() -> None:
    """Rebuild the database and say what it holds."""
    target = engine()
    counts = seed(target)
    on_sqlite = target.dialect.name == "sqlite"
    name = Path(str(target.url.database)).name if on_sqlite else "Supabase"
    print(
        f"Seeded {counts['claims']} claims, {counts['policies']} policies, "
        f"{counts['customers']} customers and {counts['handlers']} handlers "
        f"into {name}"
    )


if __name__ == "__main__":
    main()
