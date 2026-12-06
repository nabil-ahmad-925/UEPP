"""What the repository modules share."""
from typing import Iterable

from sqlalchemy import Select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session


def upsert_rows(session: Session, model: type, tenant: str, rows: Iterable[dict], *, update: bool = True) -> None:
    """Insert the rows. On an id that already exists: update it (own tenant only), or leave it when update=False."""
    rows = [{**row, "tenant_id": tenant} for row in rows]
    if not rows:
        return
    table = model.__table__
    key = list(table.primary_key)[0]
    columns = list(rows[0])
    changeable = [c for c in columns if c not in (key.name, "tenant_id")]

    statement = insert(table)
    if update and changeable:
        statement = statement.on_conflict_do_update(
            index_elements=[key],
            set_={c: statement.excluded[c] for c in changeable},
            where=table.c.tenant_id == statement.excluded.tenant_id,   # never another tenant's row
        )
    else:
        statement = statement.on_conflict_do_nothing(index_elements=[key])
    session.execute(statement, [{c: row[c] for c in columns} for row in rows])


def fetch_all(session: Session, query: Select) -> list[dict]:
    return [dict(row) for row in session.execute(query).mappings()]


def fetch_one(session: Session, query: Select) -> dict | None:
    row = session.execute(query).mappings().first()
    return dict(row) if row else None
