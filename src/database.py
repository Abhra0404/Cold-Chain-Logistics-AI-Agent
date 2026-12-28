import os

from sqlalchemy import URL, Engine, create_engine


def create_database_engine(
    username: str | None = None,
    password: str | None = None,
) -> Engine:
    db_user = username if username is not None else os.getenv("DB_AGENT_USER", "fde_agent")
    db_password = password if password is not None else os.getenv("DB_AGENT_PASSWORD")
    if not db_user:
        raise ValueError("Set a database username in the project .env file.")
    if not db_password:
        raise ValueError("Set DB_AGENT_PASSWORD in the project .env file.")

    try:
        db_port = int(os.getenv("DB_PORT", "5432"))
    except ValueError as exc:
        raise ValueError("DB_PORT must be an integer.") from exc

    database_url = URL.create(
        "postgresql+psycopg",
        username=db_user,
        password=db_password,
        host=os.getenv("DB_HOST", "localhost"),
        port=db_port,
        database=os.getenv("DB_NAME", "cold_chain"),
    )
    return create_engine(database_url, pool_pre_ping=True)
