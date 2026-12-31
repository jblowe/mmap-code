from __future__ import annotations
from typing import Dict, List

from sqlalchemy import text
from sqlalchemy.engine import Engine

from crosswalk import ColumnMeta


def load_schema(engine: Engine, schema: str = "public") -> Dict[str, List[ColumnMeta]]:
    """Introspect a Postgres database into {table_name: [ColumnMeta, ...]}.

    - Only tables are included (views are not editable here).
    - Columns are returned in their natural (ordinal) order.
    - The catalogs are read, not ``information_schema``: that lists only what the
      signed-in user may access, and the crosswalk file written from the result is
      shared by everyone.
    - ``label`` defaults to the column name (there is no separate label source).
    """
    sql = text(
        """
        SELECT c.relname AS table_name, a.attname AS column_name,
               format_type(a.atttypid, NULL) AS data_type
        FROM pg_class AS c
        JOIN pg_namespace AS n ON n.oid = c.relnamespace
        JOIN pg_attribute AS a ON a.attrelid = c.oid
        WHERE n.nspname = :schema
          AND c.relkind IN ('r', 'p')
          AND a.attnum > 0
          AND NOT a.attisdropped
        ORDER BY c.relname, a.attnum
        """
    )
    tables: Dict[str, List[ColumnMeta]] = {}
    with engine.connect() as conn:
        for row in conn.execute(sql, {"schema": schema}).mappings():
            name = row["column_name"]
            tables.setdefault(row["table_name"], []).append(
                ColumnMeta(name=name, label=name, data_type=row["data_type"] or "text")
            )
    return tables
