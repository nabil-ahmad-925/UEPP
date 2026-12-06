"""The database connection. All access goes through Database.session()."""
from contextlib import contextmanager
from typing import Iterator

import psycopg
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


class Database:
    def __init__(self, url: str, pool_size: int = 5):
        # prepare_threshold=None keeps Supabase's transaction pooler working.
        self.engine = create_engine(
            "postgresql+psycopg://", creator=lambda: psycopg.connect(url, prepare_threshold=None),
            pool_size=pool_size, max_overflow=0, pool_pre_ping=True,
        )

    @contextmanager
    def session(self) -> Iterator[Session]:
        """One transaction: committed at the end of the block, rolled back on an error."""
        with Session(self.engine, expire_on_commit=False) as session, session.begin():
            yield session

    def close(self) -> None:
        self.engine.dispose()
