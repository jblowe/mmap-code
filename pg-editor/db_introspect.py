#!/usr/bin/env python3
"""Standalone Postgres schema introspection -> TSV on stdout.

Usage:
    python db_introspect.py "postgresql://user:pass@host:5432/dbname" [--schema public]

Emits a single TSV to stdout containing two sections, each with its own header:

  # TABLES
  table_name<TAB>column_count<TAB>row_count
  ...

  # COLUMNS
  schema<TAB>table_name<TAB>column_name<TAB>column_label<TAB>ordinal_position<TAB>data_type
  ...

The COLUMNS section (not the whole output) matches the pg-editor "crosswalk"
layout: copied to its own file, header included, it can be used as a crosswalk
(column_label defaults to column_name). Only what the database user has access
to is listed.

Independent of the Flask app: the only dependency is SQLAlchemy.
"""
from __future__ import annotations

import argparse
import sys

from sqlalchemy import create_engine, text


def _normalize_url(url: str) -> str:
    """Accept a plain libpq/psql URL and let SQLAlchemy pick a driver.

    ``postgresql://...`` already resolves to psycopg2 under SQLAlchemy, and the
    ``postgres://`` alias is rewritten to ``postgresql://`` for compatibility.
    """
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


def introspect(url: str, schema: str) -> None:
    engine = create_engine(_normalize_url(url), pool_pre_ping=True, future=True)

    columns_sql = text(
        """
        SELECT c.table_name, c.column_name, c.ordinal_position, c.data_type
        FROM information_schema.columns AS c
        JOIN information_schema.tables AS t
          ON t.table_schema = c.table_schema
         AND t.table_name  = c.table_name
        WHERE c.table_schema = :schema
          AND t.table_type = 'BASE TABLE'
        ORDER BY c.table_name, c.ordinal_position
        """
    )

    out = sys.stdout
    with engine.connect() as conn:
        # Gather columns grouped by table (natural / ordinal order preserved).
        columns: dict[str, list[tuple[int, str, str]]] = {}
        for row in conn.execute(columns_sql, {"schema": schema}).mappings():
            columns.setdefault(row["table_name"], []).append(
                (row["ordinal_position"], row["column_name"], row["data_type"] or "text")
            )

        tables = sorted(columns.keys(), key=str.lower)

        # Exact row counts per table (quote identifiers, doubling embedded quotes).
        row_counts: dict[str, int] = {}
        for table in tables:
            ident = '"%s"."%s"' % (schema.replace('"', '""'), table.replace('"', '""'))
            row_counts[table] = conn.execute(
                text(f"SELECT count(*) FROM {ident}")
            ).scalar_one()

        # Section 1: tables with column and row counts.
        out.write("# TABLES\n")
        out.write("table_name\tcolumn_count\trow_count\n")
        for table in tables:
            out.write(f"{table}\t{len(columns[table])}\t{row_counts[table]}\n")

        out.write("\n")

        # Section 2: crosswalk-style column list.
        out.write("# COLUMNS\n")
        out.write("schema\ttable_name\tcolumn_name\tcolumn_label\tordinal_position\tdata_type\n")
        for table in tables:
            for ordinal, name, dtype in columns[table]:
                out.write(f"{schema}\t{table}\t{name}\t{name}\t{ordinal}\t{dtype}\n")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Introspect a Postgres database and emit a two-section TSV to stdout."
    )
    parser.add_argument("connect_str", help='Postgres connect URL, e.g. "postgresql://user:pass@host:5432/dbname"')
    parser.add_argument("--schema", default="public", help="Schema to introspect (default: public)")
    args = parser.parse_args()

    try:
        introspect(args.connect_str, args.schema)
    except Exception as exc:  # keep CLI output clean; full trace not useful to end users
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
