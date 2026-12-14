"""Check the deploy environment before migrations run, and fail with a clear message.

    python -m scripts.preflight

Hosting logs then say exactly what's wrong (e.g. the database URL is unset or the
database is gone) instead of a long SQLAlchemy traceback.
"""

import os
import sys

from sqlalchemy import create_engine, text

from app.core.config import get_settings


def main() -> int:
    settings = get_settings()
    problems: list[str] = []

    if settings.environment.lower() == "production" and not os.environ.get("DATABASE_URL"):
        problems.append("DATABASE_URL is not set. Point it at a Postgres database with pgvector.")
    else:
        try:
            engine = create_engine(settings.database_url, pool_pre_ping=True)
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception as exc:  # noqa: BLE001 -- any failure here is a config problem
            problems.append(
                "Can't connect to the database in DATABASE_URL "
                f"({type(exc).__name__}). Check that the database still exists "
                "(free Render Postgres databases expire after 30 days) and that the URL is current."
            )

    if settings.use_llm_agents and not settings.anthropic_api_key:
        print("preflight: USE_LLM_AGENTS is on but ANTHROPIC_API_KEY is empty; using heuristics.")

    if problems:
        for problem in problems:
            print(f"preflight: ERROR: {problem}", file=sys.stderr)
        return 1
    print("preflight: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
