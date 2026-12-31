"""Connecting to Postgres."""
from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine

IDLE_CLOSE = 300    # the server closes an idle connection: a database has few to spare


def make_db_url(server: dict, user: str, password: str) -> URL:
    """A URL for one entry of the server list. URL.create takes each part as it is,
    so no character in a password can change which server is connected to."""
    query = {"sslmode": server["sslmode"]} if server.get("sslmode") else {}
    return URL.create(
        "postgresql+psycopg2", username=user, password=password,
        host=server.get("host", "localhost"), port=int(server.get("port", 5432)),
        database=server["dbname"], query=query,
    )


def get_engine(url: URL) -> Engine:
    """One engine per sign-in, keeping a connection ready: the database may be far
    from the app. pool_pre_ping replaces a connection the server has closed."""
    return create_engine(
        url, future=True, pool_pre_ping=True, pool_size=1, max_overflow=4,
        connect_args={
            "connect_timeout": 10,
            "application_name": "pg-editor",
            "options": f"-c idle_session_timeout={IDLE_CLOSE * 1000}",
        },
    )


def identify(engine: Engine) -> dict:
    """Which database we are on, and as whom. Also the test that sign-in works."""
    with engine.connect() as conn:
        row = conn.execute(text(
            """
            SELECT current_database() AS db, current_user AS usr,
                   current_schema() AS schema,
                   inet_server_addr()::text AS server_addr,
                   inet_server_port() AS server_port
            """
        )).mappings().first()
    return dict(row) if row else {}
