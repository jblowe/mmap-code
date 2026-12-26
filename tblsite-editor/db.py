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
STORIES = sql.Identifier("tblStories")
# tblStories columns that come in pairs: <name>_Lo and <name>_En
STORY_PARTS = [("Village_Name", "Village"), ("Title", "Title"),
               ("History_Settlement", "History of settlement"),
               ("History_Modifications", "Modifications over time"),
               ("Chance_Finds", "Chance finds"), ("Observations", "Observations"),
               ("Archaeological_Sites", "Archaeological sites"),
               ("Surveyed_Sites", "Sites surveyed"),
               ("Archaeological_Evidence", "Archaeological evidence")]
PEOPLE = sql.Identifier("tblParticipants")
# tblParticipants columns that come in pairs: <name>_Lo and <name>_En. Age stands alone.
PERSON_PARTS = [("Honorific", "Honorific"), ("Name", "Name"),
                ("Occupation", "Occupation"), ("Ethnicity", "Ethnicity")]
ROLES = ("interviewer", "informant")
LAOS_NOW = "date_trunc('second', now() AT TIME ZONE 'Asia/Vientiane')"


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
    # the stories are optional too, and not every user may read them
    cur.execute("""SELECT coalesce(has_table_privilege(to_regclass('"tblStories"'), 'SELECT'), false)
                          AND coalesce(has_table_privilege(to_regclass('"tblStorySites"'), 'SELECT'), false)
                          AS ok""")
    stories = cur.fetchone()["ok"]
    cur.execute("""SELECT coalesce(has_table_privilege(to_regclass('"tblParticipants"'), 'SELECT'), false)
                          AND coalesce(has_table_privilege(to_regclass('"tblStoryParticipants"'), 'SELECT'), false)
                          AS ok""")
    people = cur.fetchone()["ok"]
    manage = False
    if people:
        cur.execute("""SELECT has_table_privilege('"tblParticipants"', 'INSERT')
                          AND has_table_privilege('"tblParticipants"', 'DELETE')
                          AND has_table_privilege('"tblStoryParticipants"', 'INSERT')
                          AND has_table_privilege('"tblStoryParticipants"', 'DELETE') AS ok""")
        manage = cur.fetchone()["ok"]
    return {
        "manage_people": manage,
        "people": people,
        "stories": stories,
        "columns": columns,
        "history": "old_row" in history,
        "who": "changed_by" in history,
        # the triggers are optional: see sql/01_history.sql
        "stamps": "tblSite_stamp" in triggers,
        "keeps_deleted": "old_row" in history and "tblSite_keep_deleted" in triggers,
    }


def list_sites(cur, info, q="", district="", status=""):
    """Every matching site: the page sorts them itself."""
    columns = info["columns"]
    shown = [c for c in (KEY, "Site_Name", "Site_Short", "Vill_Name", "district",
                         "Site_Date", "Load_Status") if c in columns]
    where, args = [], []
    if q:
        searched = [c for c in ("Site_Name", "Site_Short", "Vill_Name") if c in columns]
        where.append(sql.SQL("({})").format(sql.SQL(" OR ").join(
            sql.SQL("{} ILIKE %s").format(sql.Identifier(c)) for c in searched)))
        pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        args += [pattern] * len(searched)
    if district and "district" in columns:
        where.append(sql.SQL('"district" = %s'))
        args.append(district)
    if status and "Load_Status" in columns:
        if status == "accepted":
            where.append(sql.SQL('coalesce("Load_Status", \'\') = \'\''))
        else:
            where.append(sql.SQL('"Load_Status" = %s'))
            args.append(status)
    clause = sql.SQL("WHERE ") + sql.SQL(" AND ").join(where) if where else sql.SQL("")
    cur.execute(sql.SQL("SELECT {} FROM {} {} ORDER BY {}").format(
        sql.SQL(", ").join(map(sql.Identifier, shown)), TABLE, clause, by_name(info)), args)
    return cur.fetchall()


def story_links(cur, info):
    """{site Record_No: [Story_ID, ...]}"""
    if not info["stories"]:
        return {}
    cur.execute('SELECT "Site_Record_No" AS site, "Story_ID" AS story FROM "tblStorySites" ORDER BY 1, 2')
    links = {}
    for row in cur.fetchall():
        links.setdefault(row["site"], []).append(row["story"])
    return links


def get_story(cur, story_id, lock=False):
    cur.execute(sql.SQL('SELECT xmin::text AS "_version", * FROM {} WHERE "Story_ID" = %s {}').format(
        STORIES, sql.SQL("FOR UPDATE" if lock else "")), (story_id,))
    row = cur.fetchone()
    if row is None:
        return None, None
    return row, row.pop("_version")


def update_story(cur, story_id, version, changes):
    row, current = get_story(cur, story_id, lock=True)
    if row is None or current != version:
        raise Conflict()
    if changes:
        sets = [sql.SQL("{} = %s").format(sql.Identifier(k)) for k in changes]
        cur.execute(sql.SQL('UPDATE {} SET {} WHERE "Story_ID" = %s').format(
            STORIES, sql.SQL(", ").join(sets)), list(changes.values()) + [story_id])


def get_people(cur, story_id):
    """Everyone in a story, interviewers first. A person in both roles appears once."""
    cur.execute("""SELECT p.xmin::text AS "_version", sp."Role", p.*
                   FROM "tblStoryParticipants" sp JOIN "tblParticipants" p USING ("Participant_ID")
                   WHERE sp."Story_ID" = %s
                   ORDER BY sp."Role" = 'informant', sp."Seq", p."Participant_ID" """, (story_id,))
    people = {}
    for row in cur.fetchall():
        role = row.pop("Role")
        person = people.setdefault(row["Participant_ID"], dict(row, roles=[]))
        person["roles"].append(role)
    return list(people.values())


def update_person(cur, participant_id, version, changes):
    """People are shared between stories, so each has a version of its own."""
    cur.execute(sql.SQL('SELECT xmin::text AS v FROM {} WHERE "Participant_ID" = %s FOR UPDATE').format(
        PEOPLE), (participant_id,))
    row = cur.fetchone()
    if row is None or row["v"] != version:
        raise Conflict()
    sets = [sql.SQL("{} = %s").format(sql.Identifier(k)) for k in changes]
    cur.execute(sql.SQL('UPDATE {} SET {} WHERE "Participant_ID" = %s').format(
        PEOPLE, sql.SQL(", ").join(sets)), list(changes.values()) + [participant_id])


def known_people(cur, story_id, role):
    """People who have had this role somewhere, but do not have it in this story."""
    cur.execute("""SELECT p."Participant_ID" AS id,
                          coalesce(nullif(p."Name_En", ''), nullif(p."Name_Lo", '')) AS name
                   FROM "tblParticipants" p
                   WHERE EXISTS (SELECT 1 FROM "tblStoryParticipants" s
                                 WHERE s."Participant_ID" = p."Participant_ID" AND s."Role" = %(role)s)
                     AND NOT EXISTS (SELECT 1 FROM "tblStoryParticipants" s
                                     WHERE s."Participant_ID" = p."Participant_ID" AND s."Role" = %(role)s
                                       AND s."Story_ID" = %(story)s)
                   ORDER BY 2, 1""", {"role": role, "story": story_id})
    return [r for r in cur.fetchall() if r["name"]]


def add_person(cur, story_id, role, participant_id=None):
    """Put a known person, or a new blank one, into a story. Returns their ID."""
    if participant_id is None:
        cur.execute('INSERT INTO "tblParticipants" DEFAULT VALUES RETURNING "Participant_ID" AS id')
        participant_id = cur.fetchone()["id"]
    cur.execute("""INSERT INTO "tblStoryParticipants" ("Story_ID", "Participant_ID", "Role", "Seq")
                   SELECT %(story)s, %(person)s, %(role)s, coalesce(max("Seq"), 0) + 1
                   FROM "tblStoryParticipants" WHERE "Story_ID" = %(story)s AND "Role" = %(role)s
                   ON CONFLICT DO NOTHING""",
                {"story": story_id, "person": participant_id, "role": role})
    return participant_id


def remove_person(cur, story_id, role, participant_id):
    """Take someone out of a story. A person left in no story is deleted: True if so."""
    cur.execute('DELETE FROM "tblStoryParticipants" '
                'WHERE "Story_ID" = %s AND "Participant_ID" = %s AND "Role" = %s',
                (story_id, participant_id, role))
    if not cur.rowcount:
        raise Conflict()
    cur.execute('DELETE FROM "tblParticipants" p WHERE "Participant_ID" = %s AND NOT EXISTS '
                '(SELECT 1 FROM "tblStoryParticipants" s WHERE s."Participant_ID" = p."Participant_ID")',
                (participant_id,))
    return cur.rowcount == 1


def by_name(info):
    name = sql.Identifier("Site_Name" if "Site_Name" in info["columns"] else KEY)
    return sql.SQL("lower({}::text), {}").format(name, sql.Identifier(KEY))


def neighbours(cur, info, record_no):
    """The records before and after this one, by site name."""
    cur.execute(sql.SQL("SELECT {} AS n FROM {} ORDER BY {}").format(
        sql.Identifier(KEY), TABLE, by_name(info)))
    numbers = [r["n"] for r in cur.fetchall()]
    if record_no not in numbers:
        return None, None
    i = numbers.index(record_no)
    return (numbers[i - 1] if i else None), (numbers[i + 1] if i + 1 < len(numbers) else None)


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
