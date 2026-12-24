"""Reading and writing tblSite. Every call runs in one transaction."""
from __future__ import annotations

from contextlib import contextmanager

import psycopg2
from psycopg2 import sql
from psycopg2.extras import RealDictCursor

TABLE = sql.Identifier("tblSite")
HISTORY = sql.Identifier("tblSite_history")
KEY = "Record_No"
MARKS = ("new", "duplicate")            # what the Accept button clears
LAOS_NOW = "date_trunc('second', now() AT TIME ZONE 'Asia/Vientiane')"
PAGE_SIZE = 50


class Conflict(Exception):
    """The record changed, or vanished, since it was read."""


@contextmanager
def transaction(creds):
    conn = psycopg2.connect(connect_timeout=10, application_name="tblsite-editor", **creds)
    try:
        with conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                yield cur
    finally:
        conn.close()


def describe(cur):
    """What this database has: tblSite's columns and the history safeguards."""
    cur.execute("""SELECT a.attrelid::regclass::text AS rel, a.attname AS name,
                          format_type(a.atttypid, NULL) AS type
                   FROM pg_attribute a
                   WHERE a.attrelid IN (to_regclass('"tblSite"'), to_regclass('"tblSite_history"'))
                     AND a.attnum > 0 AND NOT a.attisdropped
                   ORDER BY a.attrelid, a.attnum""")
    columns, history = {}, set()
    for row in cur.fetchall():
        if row["rel"].strip('"') == "tblSite":
            columns[row["name"]] = row["type"]
        else:
            history.add(row["name"])
    if not columns:
        raise psycopg2.ProgrammingError('no table "tblSite" that this user can see')
    cur.execute("""SELECT tgname FROM pg_trigger
                   WHERE tgrelid = to_regclass('"tblSite"') AND tgenabled <> 'D'""")
    triggers = {r["tgname"] for r in cur.fetchall()}
    return {
        "columns": columns,
        "history": "old_row" in history,
        "who": "changed_by" in history,
        # the triggers are optional: see sql/01_history.sql
        "stamps": "tblSite_stamp" in triggers,
        "keeps_deleted": "old_row" in history and "tblSite_keep_deleted" in triggers,
    }


def list_sites(cur, info, q="", province="", district="", status="", page=1):
    columns = info["columns"]
    shown = [c for c in (KEY, "Site_Name", "Site_Short", "Vill_Name", "district", "province",
                         "Site_Date", "Load_Status") if c in columns]
    where, args = [], []
    if q:
        searched = [c for c in ("Site_Name", "Site_Short", "Vill_Name") if c in columns]
        where.append(sql.SQL("({})").format(sql.SQL(" OR ").join(
            sql.SQL("{} ILIKE %s").format(sql.Identifier(c)) for c in searched)))
        pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        args += [pattern] * len(searched)
    for column, value in (("province", province), ("district", district)):
        if value and column in columns:
            where.append(sql.SQL("{} = %s").format(sql.Identifier(column)))
            args.append(value)
    if status and "Load_Status" in columns:
        if status == "accepted":
            where.append(sql.SQL('coalesce("Load_Status", \'\') = \'\''))
        else:
            where.append(sql.SQL('"Load_Status" = %s'))
            args.append(status)
    clause = sql.SQL("WHERE ") + sql.SQL(" AND ").join(where) if where else sql.SQL("")
    cur.execute(sql.SQL("SELECT count(*) AS n FROM {} {}").format(TABLE, clause), args)
    total = cur.fetchone()["n"]
    order = sql.Identifier("Site_Name" if "Site_Name" in columns else KEY)
    cur.execute(sql.SQL("SELECT {} FROM {} {} ORDER BY lower({}::text), {} LIMIT %s OFFSET %s").format(
        sql.SQL(", ").join(map(sql.Identifier, shown)), TABLE, clause, order, sql.Identifier(KEY)),
        args + [PAGE_SIZE, (page - 1) * PAGE_SIZE])
    return cur.fetchall(), total


def distinct(cur, info, column):
    if column not in info["columns"]:
        return []
    cur.execute(sql.SQL("SELECT DISTINCT {c} AS v FROM {t} WHERE coalesce({c}, '') <> '' ORDER BY 1")
                .format(c=sql.Identifier(column), t=TABLE))
    return [r["v"] for r in cur.fetchall()]


def get(cur, record_no, lock=False):
    """The row and its version, which changes whenever the row is rewritten."""
    cur.execute(sql.SQL('SELECT xmin::text AS "_version", * FROM {} WHERE {} = %s {}').format(
        TABLE, sql.Identifier(KEY), sql.SQL("FOR UPDATE" if lock else "")), (record_no,))
    row = cur.fetchone()
    if row is None:
        return None, None
    return row, row.pop("_version")


def stamp_needed(info):
    """Without the tblSite_stamp trigger the app must date its own changes."""
    return not info["stamps"] and "Last_Modified" in info["columns"]


def update(cur, info, record_no, version, changes):
    row, current = get(cur, record_no, lock=True)
    if row is None or current != version:
        raise Conflict()
    if changes:
        sets = [sql.SQL("{} = %s").format(sql.Identifier(k)) for k in changes]
        if stamp_needed(info):
            sets.append(sql.SQL('"Last_Modified" = ' + LAOS_NOW))
        cur.execute(sql.SQL("UPDATE {} SET {} WHERE {} = %s").format(
            TABLE, sql.SQL(", ").join(sets), sql.Identifier(KEY)), list(changes.values()) + [record_no])


def insert(cur, info, values):
    names = list(values)
    items = [sql.Identifier(n) for n in names]
    marks = [sql.Placeholder() for _ in names]
    if "Initial_Date" in info["columns"] and "Initial_Date" not in values:
        items.append(sql.Identifier("Initial_Date"))
        marks.append(sql.SQL(LAOS_NOW))
    if stamp_needed(info) and "Last_Modified" not in values:
        items.append(sql.Identifier("Last_Modified"))
        marks.append(sql.SQL(LAOS_NOW))
    cur.execute(sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING {}").format(
        TABLE, sql.SQL(", ").join(items), sql.SQL(", ").join(marks), sql.Identifier(KEY)),
        [values[n] for n in names])
    return cur.fetchone()[KEY]


def delete(cur, record_no, version):
    """Permanent, unless the tblSite_keep_deleted trigger copies the row to the history."""
    row, current = get(cur, record_no, lock=True)
    if row is None or current != version:
        raise Conflict()
    cur.execute(sql.SQL("DELETE FROM {} WHERE {} = %s").format(TABLE, sql.Identifier(KEY)), (record_no,))


def accept(cur, record_no):
    cur.execute(sql.SQL('UPDATE {} SET "Load_Status" = NULL WHERE {} = %s AND "Load_Status" IN %s').format(
        TABLE, sql.Identifier(KEY)), (record_no, MARKS))
    return cur.rowcount == 1


def history(cur, info, record_no):
    """Earlier versions, newest first, each with the columns changed after it."""
    who = sql.SQL("changed_by" if info["who"] else "NULL AS changed_by")
    cur.execute(sql.SQL('SELECT replaced_at, old_row, {} FROM {} WHERE "Record_No" = %s '
                        'ORDER BY history_id DESC').format(who, HISTORY), (record_no,))
    rows = cur.fetchall()
    cur.execute(sql.SQL("SELECT to_jsonb(t) AS now FROM {} t WHERE {} = %s").format(
        TABLE, sql.Identifier(KEY)), (record_no,))
    found = cur.fetchone()
    newer = found["now"] if found else None
    entries = []
    for row in rows:
        old = row["old_row"]
        changed = [] if newer is None else [
            (k, old.get(k), newer.get(k)) for k in info["columns"]
            if k not in ("Load_Hash", "Last_Modified") and old.get(k) != newer.get(k)]
        entries.append({"at": row["replaced_at"], "by": row["changed_by"],
                        "deleted": newer is None, "changes": changed})
        newer = old
    return entries
