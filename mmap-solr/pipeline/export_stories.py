#!/usr/bin/env python3
"""Export the village interview stories as JSON for the Site Catalog.

Usage: export_stories.py CONNECT_STRING > mmap-stories.json

A site gets every story of its village ("Village_ID"). The story tables are
loaded by ../../site-stories. A database without them gives an empty result, so
the catalog is then built without story links.
"""
import json
import sys

from csv_to_postgres import _import_psycopg

SECTIONS = ("History_Settlement", "History_Modifications", "Chance_Finds", "Observations",
            "Archaeological_Sites", "Surveyed_Sites", "Archaeological_Evidence")


def rows(cur, query):
    cur.execute(query)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def export(cur):
    """Return {site Record_No: [story, ...]}, oldest interview first."""
    cur.execute("""SELECT to_regclass('public."tblStories"')""")
    if cur.fetchone()[0] is None:
        print("no story tables in this database: no story links", file=sys.stderr)
        return {}

    people = {}
    for p in rows(cur, 'SELECT sp."Story_ID", sp."Role", p.* FROM "tblStoryParticipants" sp'
                       ' JOIN "tblParticipants" p USING ("Participant_ID") ORDER BY sp."Seq"'):
        people.setdefault((p["Story_ID"], p["Role"]), []).append(p)

    stories = {}
    for s in rows(cur, 'SELECT * FROM "tblStories"'):
        story = {
            "interview_date": s["Interview_Date"].isoformat() if s["Interview_Date"] else None,
            "informants": people.get((s["Story_ID"], "informant"), []),
            "interviewers": people.get((s["Story_ID"], "interviewer"), []),
        }
        for name in ("Title", *SECTIONS):
            for lang in ("En", "Lo"):
                story[f"{name}_{lang}"] = s.get(f"{name}_{lang}")  # older tables lack some
        story["Translation_Note"] = s.get("Translation_Note")
        stories[s["Story_ID"]] = story

    by_site = {}
    for link in rows(cur, 'SELECT t."Record_No", s."Story_ID" FROM "tblSite" t'
                          ' JOIN "tblStories" s USING ("Village_ID")'
                          ' ORDER BY s."Interview_Date", s."Story_ID"'):
        by_site.setdefault(str(link["Record_No"]), []).append(stories[link["Story_ID"]])
    return by_site


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    _, _, connect = _import_psycopg()
    conn = connect(sys.argv[1])
    try:
        json.dump(export(conn.cursor()), sys.stdout, ensure_ascii=False, indent=1)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
