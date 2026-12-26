"""Village lookup/creation and the truncate-and-reload of the story tables."""
import re
from datetime import date

from parse import SECTIONS

ADDED_MARK = "Added by site-stories import"

SCHEMA = """
CREATE TABLE IF NOT EXISTS "tblStories" (
  "Story_ID"         integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  "Village_ID"       integer,
  "Village_Name_En"  text, "Village_Name_Lo" text,
  "Title_En"         text, "Title_Lo"        text,
  "Interview_Date"   date,
  "History_Settlement_En"    text, "History_Settlement_Lo"    text,
  "History_Modifications_En" text, "History_Modifications_Lo" text,
  "Chance_Finds_En"          text, "Chance_Finds_Lo"          text,
  "Observations_En"          text, "Observations_Lo"          text,
  "Editor_Notes"     text,
  "Source_File"      text UNIQUE
);
ALTER TABLE "tblStories"
  ADD COLUMN IF NOT EXISTS "Archaeological_Sites_En"    text,
  ADD COLUMN IF NOT EXISTS "Archaeological_Sites_Lo"    text,
  ADD COLUMN IF NOT EXISTS "Surveyed_Sites_En"          text,
  ADD COLUMN IF NOT EXISTS "Surveyed_Sites_Lo"          text,
  ADD COLUMN IF NOT EXISTS "Archaeological_Evidence_En" text,
  ADD COLUMN IF NOT EXISTS "Archaeological_Evidence_Lo" text,
  ADD COLUMN IF NOT EXISTS "Translation_Note"           text,
  ADD COLUMN IF NOT EXISTS "Reviewed"                   boolean NOT NULL DEFAULT false;
CREATE TABLE IF NOT EXISTS "tblParticipants" (
  "Participant_ID" integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  "Honorific_En"   text, "Honorific_Lo"  text,
  "Name_En"        text, "Name_Lo"       text,
  "Age"            integer,
  "Occupation_En"  text, "Occupation_Lo" text,
  "Ethnicity_En"   text, "Ethnicity_Lo"  text
);
CREATE TABLE IF NOT EXISTS "tblStoryParticipants" (
  "Story_ID"       integer REFERENCES "tblStories" ON DELETE CASCADE,
  "Participant_ID" integer REFERENCES "tblParticipants" ON DELETE CASCADE,
  "Role"           text CHECK ("Role" IN ('informant','interviewer')),
  "Seq"            integer,
  PRIMARY KEY ("Story_ID", "Participant_ID", "Role")
);
CREATE TABLE IF NOT EXISTS "tblStorySites" (
  "Story_ID"       integer REFERENCES "tblStories" ON DELETE CASCADE,
  "Site_Record_No" integer REFERENCES "tblSite" ("Record_No") ON DELETE CASCADE,
  PRIMARY KEY ("Story_ID", "Site_Record_No")
);
"""


def name_key(s, village=False):
    s = (s or "").lower().strip()
    if village:
        s = re.sub(r"^ban\s+", "", s)
    return re.sub(r"[^a-z0-9]", "", s)


def resolve_villages(cur, villages, province, first_date, warnings):
    """Set v['id'] for every village in use, adding the missing ones to tblVillage."""
    cur.execute('SELECT "Location_ID", "Village_Name", "Province" FROM "tblVillage"')
    existing = cur.fetchall()
    for v in villages:
        keys = {name_key(n, True) for n in [v["name"], *v.get("aliases", [])]}
        hits = [r for r in existing if name_key(r[1], True) in keys]
        hits = [r for r in hits if r[2] in (province, None, "")]  # not a namesake elsewhere
        if len(hits) > 1:
            warnings.append(f"{v['name']}: several tblVillage rows match "
                            f"(Location_ID {', '.join(str(r[0]) for r in hits)}); used the first")
        if hits:
            v["id"] = hits[0][0]
            continue
        cur.execute('LOCK TABLE "tblVillage" IN SHARE ROW EXCLUSIVE MODE')
        cur.execute('SELECT coalesce(max("Location_ID"), 0) + 1 FROM "tblVillage"')
        v["id"] = cur.fetchone()[0]
        comment = f"{ADDED_MARK} on {date.today()}. {v.get('comments', '')}".strip()
        cur.execute(
            'INSERT INTO "tblVillage" ("Location_ID", "Village_Name", "Province", "Encounter_Date",'
            ' "Ethnic_Group", "Households", "Population", "Comments")'
            " VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (v["id"], v["name"], province, first_date.get(v["name"]), v.get("ethnic_group"),
             v.get("households"), v.get("population"), comment))
        v["new"] = True


def added_villages(cur):
    cur.execute('SELECT "Location_ID", "Village_Name", "Comments" FROM "tblVillage"'
                ' WHERE "Comments" LIKE %s ORDER BY "Location_ID"', (ADDED_MARK + "%",))
    return cur.fetchall()


def match_sites(cur, names, warnings, story):
    cur.execute('SELECT "Record_No", "Site_Name" FROM "tblSite"')
    rows = cur.fetchall()
    found = []
    for name in names:
        hits = [r[0] for r in rows if name_key(r[1]) == name_key(name)]
        if not hits:
            warnings.append(f"{story}: no tblSite row named '{name}'")
        elif len(hits) > 1:
            warnings.append(f"{story}: tblSite has {len(hits)} rows named like '{name}' "
                            f"(Record_No {', '.join(map(str, hits))}); linked all")
        found.extend(h for h in hits if h not in found)
    return found


def _insert(cur, table, row, returning=None):
    cols = ", ".join(f'"{c}"' for c in row)
    sql = f'INSERT INTO "{table}" ({cols}) VALUES ({", ".join(["%s"] * len(row))})'
    if returning:
        sql += f' RETURNING "{returning}"'
    cur.execute(sql, list(row.values()))
    return cur.fetchone()[0] if returning else None


def reload_tables(cur, stories, people):
    cur.execute(SCHEMA)
    cur.execute('TRUNCATE "tblStorySites", "tblStoryParticipants", "tblStories", "tblParticipants"'
                " RESTART IDENTITY")
    ids = {}
    for key, p in people.items():
        ids[key] = _insert(cur, "tblParticipants", {
            "Honorific_En": p.get("honorific_en"), "Honorific_Lo": p.get("honorific_lo"),
            "Name_En": p.get("name_en"), "Name_Lo": p.get("name_lo"), "Age": p.get("age"),
            "Occupation_En": p.get("occupation_en"), "Occupation_Lo": p.get("occupation_lo"),
            "Ethnicity_En": p.get("ethnicity_en"), "Ethnicity_Lo": p.get("ethnicity_lo"),
        }, returning="Participant_ID")
    for s in stories:
        row = {
            "Village_ID": s["village"]["id"],
            "Village_Name_En": s["village"]["name_en"], "Village_Name_Lo": s["village"]["name_lo"],
            "Title_En": s["title"]["en"], "Title_Lo": s["title"]["lo"],
            "Interview_Date": s["interview_date"],
        }
        for field in SECTIONS:
            col = "_".join(w.title() for w in field.split("_"))
            row[col + "_En"] = s[field]["en"]
            row[col + "_Lo"] = s[field]["lo"]
        row["Translation_Note"] = s["translation_note"]
        row["Editor_Notes"] = "\n".join(s["editor_notes"]) or None
        row["Source_File"] = s["source_file"]
        sid = _insert(cur, "tblStories", row, returning="Story_ID")
        for role, keys in (("informant", s["informant_keys"]), ("interviewer", s["interviewer_keys"])):
            for seq, k in enumerate(keys, 1):
                _insert(cur, "tblStoryParticipants", {
                    "Story_ID": sid, "Participant_ID": ids[k], "Role": role, "Seq": seq})
        for rec in s["site_ids"]:
            _insert(cur, "tblStorySites", {"Story_ID": sid, "Site_Record_No": rec})
