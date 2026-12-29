#!/usr/bin/env python3
"""Add new site story documents to the database. Stories already there are left as they are."""
import argparse
import json
import re
import sys
import tomllib
from datetime import date
from pathlib import Path

import psycopg2

import database
import translate
from parse import SECTIONS, norm, parse_story, removed_sections
from report import write_report

HERE = Path(__file__).resolve().parent
DEFAULT_SOURCE = (Path.home() / "Library/CloudStorage/Box-Box/MMAP-Laos/MMAP/Luang Prabang/"
                  "Site catalog/Site Stories to load")


def story_key(path):
    key = re.sub(r"[\s_-]*bil[a-z]*ngle", "", path.stem, flags=re.I)
    return re.sub(r"\s*_(jw|edit)$", "", key.strip(), flags=re.I).strip()


def collect(source, warnings):
    """Parse every story; where two files share a key, the newest wins."""
    chosen, skipped = {}, []
    paths = [p for p in sorted(source.glob("*.docx")) if not p.name.startswith("~$")]
    for path in sorted(paths, key=lambda p: p.stat().st_mtime):
        parsed = parse_story(path)
        if parsed is None:
            skipped.append(f"{path.name} (no interview found)")
            continue
        key = story_key(path)
        if key in chosen:
            skipped.append(f"{chosen[key][0].name} (older version of {path.name})")
        chosen[key] = (path, parsed)
    for path in source.glob("~$*.docx"):
        warnings.append(f"{path.name}: a document is open in Word; unsaved changes are not imported")
    return dict(sorted(chosen.items())), sorted(skipped)


def refuse(found):
    """Take out of `found` the documents with text in a removed section; say why, for each."""
    refused = []
    for key, (path, parsed) in list(found.items()):
        where = removed_sections(parsed)
        if where:
            del found[key]
            refused.append(f"{path.name}: text under " + "; ".join(f"{label} ({language})"
                           for language, label in where) + ". Move it in the document, then import again.")
    return refused


def find_village(key, parsed, cfg, override):
    by_name = {v["name"]: v for v in cfg["village"]}
    if override.get("village"):
        return by_name.get(override["village"])
    # A file named for its village must match the whole name: ປາກຈີມ is not ຈີມ.
    whole = norm(re.sub(r"^ບ້ານ\s*", "", key))
    for v in cfg["village"]:
        if whole in (norm(n) for n in v["lo"]):
            return v
    if key.startswith("ບ້ານ"):
        return None  # named for its village: other villages in the text are only mentions
    lo = parsed["lo"] or {}
    places = [p["village"] for p in lo.get("informants", []) if p["village"]]
    places.append(parsed["header"])
    for place in places:
        hits = [v for v in cfg["village"] if any(norm(n) in norm(place) for n in v["lo"])]
        if hits:
            return max(hits, key=lambda v: max(len(n) for n in v["lo"]))
    return None


UNCHECKED = "Machine translation from Lao, not yet checked by a Lao reader."
CHECKED = "Translated from Lao."


def person_key(name_en, name_lo):
    return database.name_key(name_en) if name_en else "lo:" + norm(name_lo or "")


def merge_person(people, key, values):
    """Later stories overwrite earlier values, so age and job are the most recent."""
    person = people.setdefault(key, {})
    person.update({k: v for k, v in values.items() if v not in (None, "")})


def automatic_checks(parsed, key):
    lo, en = parsed["lo"], parsed["en"]
    if not lo or not en:
        return [f"There is no {'Lao' if not lo else 'English'} text."]
    out = []
    for field in SECTIONS:
        if bool(lo.get(field)) != bool(en.get(field)):
            out.append(f"{field.replace('_', ' ').capitalize()}: filled in "
                       f"{'Lao' if lo.get(field) else 'English'} only.")
    if lo["date"] != en["date"]:
        out.append(f"Interview date: Lao {lo['date']}, English {en['date']}.")
    if len(lo["informants"]) != len(en["informants"]):
        out.append("Different number of informants.")
    for a, b in zip(lo["informants"], en["informants"]):
        if a["age"] != b["age"]:
            out.append(f"Age of {b['name']}: Lao {a['age']}, English {b['age']}.")
    if len(lo["interviewers"]) != len(en["interviewers"]):
        out.append(f"Interviewers: {len(lo['interviewers'])} in Lao, {len(en['interviewers'])} in English.")
    return out


def pair_interviewers(found, fix):
    """Pair Lao and English interviewer names by position, from stories listing equally many."""
    lo_for_en, en_for_lo = {}, {}
    for _, parsed in found.values():
        lo, en = parsed["lo"], parsed["en"]
        if lo and en and len(lo["interviewers"]) == len(en["interviewers"]):
            for a, b in zip(lo["interviewers"], en["interviewers"]):
                lo_for_en.setdefault(database.name_key(fix(b)), a)
                en_for_lo.setdefault(norm(a), fix(b))
    return lo_for_en, en_for_lo


def add_known_names(known, lo_for_en, en_for_lo):
    """Names already in the database count too: a new story may give only the Lao."""
    for p in known:
        if p["Name_En"] and p["Name_Lo"]:
            lo_for_en.setdefault(database.name_key(p["Name_En"]), p["Name_Lo"])
            en_for_lo.setdefault(norm(p["Name_Lo"]), p["Name_En"])


def build(found, cfg, review, translations, warnings, known=()):
    reviews = {r["key"]: r for r in review.get("story", [])}
    overrides = {s["key"]: s for s in cfg.get("story", [])}
    aliases = review.get("person_aliases", {})
    fix = lambda name: aliases.get(name, name)

    lo_for_en, en_for_lo = pair_interviewers(found, fix)
    add_known_names(known, lo_for_en, en_for_lo)

    stories, people, first_date = [], {}, {}
    ordered = sorted(found.items(), key=lambda kv: str((kv[1][1]["en"] or kv[1][1]["lo"])["date"]))
    for key, (path, parsed) in ordered:
        lo, en = parsed["lo"] or {}, parsed["en"] or {}
        override, rv = overrides.get(key, {}), reviews.get(key)
        village = find_village(key, parsed, cfg, override)
        if village is None:
            warnings.append(f"{key}: village not recognised; add it to stories.toml")
        when = en.get("date") or lo.get("date")
        if when is None:
            warnings.append(f"{key}: no interview date found")
        elif village:
            first_date.setdefault(village["name"], when)

        story = {
            "key": key, "source_file": path.name, "text_hash": parsed["text_hash"],
            "village_cfg": village, "interview_date": when,
            "title": {"en": en.get("title"), "lo": lo.get("title")},
            "village": {"id": None, "name_en": village["name"] if village else None,
                        "name_lo": "ບ້ານ" + village["lo"][0] if village else None},
            "site_names": override.get("sites", [key]),
            "checks": automatic_checks(parsed, key),
            "differences": (rv or {}).get("differences", []),
            "remarks": (rv or {}).get("remarks", []),
        }
        if rv is None:
            story["review_status"] = "new story, Lao and English not yet compared"
        elif rv.get("reviewed") != parsed["text_hash"]:
            story["review_status"] = f"document changed since it was reviewed (text_hash {parsed['text_hash']})"
        else:
            story["review_status"] = "reviewed"

        # English from the translation file fills only what the document lacks
        tr = translations.get(key, {})
        used = [k for k in translate.sources(parsed) if tr.get(k)]
        story["translation_note"] = None
        if used:
            note = CHECKED if tr.get("checked") else UNCHECKED
            if parsed["en"]:
                note = f"Some fields ({', '.join(used)}): {note[0].lower()}{note[1:]}"
            story["translation_note"] = note
            story["review_status"] = "translation checked" if tr.get("checked") else "translation not yet checked"
        if "village" in used:
            story["title"]["en"] = tr["village"]
        english_people = tr.get("people", []) if "people" in used else []
        if english_people and len(english_people) != len(lo.get("informants", [])):
            warnings.append(f"{key}: translation lists a different number of informants")
        for field in SECTIONS:
            english = en.get(field)
            if not english and lo.get(field):
                english = tr.get(translate.TRANSLATED[field])
                if not english:
                    warnings.append(f"{key}: {field} needs an English translation")
            story[field] = {"en": english, "lo": lo.get(field)}

        story["editor_notes"] = (
            [f"Word comment: {c}" for c in parsed["comments"]]
            + en.get("extra", []) + lo.get("extra", [])
            + [p["remark"] for p in en.get("informants", []) + lo.get("informants", []) if p["remark"]]
            + story["differences"] + story["remarks"])

        # informants: Lao and English entries correspond by position
        story["informant_keys"], story["informants"] = [], []
        li, ei = lo.get("informants", []), en.get("informants", [])
        for i in range(max(len(li), len(ei))):
            a = li[i] if i < len(li) else {}
            b = ei[i] if i < len(ei) else {}
            if i < len(english_people):
                b = dict(zip(translate.PERSON, english_people[i]))
            values = {"age": b.get("age") or a.get("age")}
            for f in ("honorific", "name", "occupation", "ethnicity"):
                values[f + "_lo"], values[f + "_en"] = a.get(f), b.get(f)
            values["name_en"] = fix(values["name_en"])
            pk = person_key(values["name_en"], values["name_lo"])
            if english_people and " " not in (values["name_en"] or "").strip():
                pk += "|" + story["village"]["name_en"]  # one name: not the same person elsewhere
            merge_person(people, pk, values)
            story["informant_keys"].append(pk)
            story["informants"].append(values)

        # interviewers: everyone named in either language
        story["interviewer_keys"], story["interviewers"] = [], []
        named = [(fix(n), lo_for_en.get(database.name_key(fix(n)))) for n in en.get("interviewers", [])]
        listed = {database.name_key(n) for n, _ in named}
        for n in lo.get("interviewers", []):
            name_en = en_for_lo.get(norm(n))
            if name_en:
                if database.name_key(name_en) not in listed:
                    named.append((name_en, n))
            elif not en.get("interviewers"):
                named.append((None, n))
            elif len(lo["interviewers"]) != len(en["interviewers"]):
                warnings.append(f"{key}: could not pair the Lao interviewer name {n}")
        for name_en, name_lo in named:
            pk = person_key(name_en, name_lo)
            merge_person(people, pk, {"name_en": name_en, "name_lo": name_lo})
            if pk not in story["interviewer_keys"]:
                story["interviewer_keys"].append(pk)
                story["interviewers"].append({"name_en": name_en, "name_lo": name_lo})
        stories.append(story)
    return stories, people, first_date


def write_json(outdir, stories):
    folder = outdir / "stories"
    folder.mkdir(parents=True, exist_ok=True)
    for s in stories:
        village = (s["village"]["name_en"] or "unknown").replace(" ", "_")
        doc = {k: s[k] for k in ("source_file", "text_hash", "village", "title")}
        doc["sites"] = s["site_names"]
        doc["interview_date"] = str(s["interview_date"]) if s["interview_date"] else None
        for k in ("informants", "interviewers", *SECTIONS, "translation_note", "editor_notes"):
            doc[k] = s[k]
        name = f"story {village} {doc['interview_date']} {s['key']}.json"
        (folder / name).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path, default=DEFAULT_SOURCE, help="folder of story .docx files")
    ap.add_argument("--dsn", default="dbname=mmap", help="Postgres connection string")
    ap.add_argument("--output", type=Path, default=HERE / "output")
    ap.add_argument("--review", type=Path, default=HERE / "local/review.toml")
    ap.add_argument("--translations", type=Path, default=HERE / "local/translations.toml")
    ap.add_argument("--no-translate", action="store_true",
                    help="do not send missing English to the Claude API")
    ap.add_argument("--dry-run", action="store_true", help="write files but roll the database back")
    args = ap.parse_args()

    cfg = tomllib.loads((HERE / "stories.toml").read_text(encoding="utf-8"))
    review = tomllib.loads(args.review.read_text(encoding="utf-8")) if args.review.exists() else {}
    warnings = [] if review else [f"{args.review} not found: no reviewed differences"]

    found, skipped = collect(args.source, warnings)
    if not found:
        sys.exit(f"No stories found in {args.source}; database left unchanged.")
    conn = psycopg2.connect(args.dsn)
    with conn, conn.cursor() as cur:
        loaded = {story_key(Path(f)): i for i, f in database.loaded_stories(cur)}
        known = database.existing_people(cur)
    for key in [k for k in found if k in loaded]:
        path, _ = found.pop(key)
        skipped.append(f"{path.name} (already loaded as story {loaded[key]}; left as it is)")
    refused = refuse(found)          # before translating, which costs money
    if not found:
        conn.close()
        sys.exit("\n".join(["Nothing to load; database left unchanged."]
                           + [f"REFUSED {r}" for r in refused] + [f"  {s}" for s in skipped]))
    if args.no_translate:
        translations = (tomllib.loads(args.translations.read_text(encoding="utf-8"))
                        if args.translations.exists() else {})
    else:  # also on a dry run: translations are kept, so each is paid for once
        lo_names, names = pair_interviewers(found, lambda n: review.get("person_aliases", {}).get(n, n))
        add_known_names(known, lo_names, names)
        translations = translate.fill(found, args.translations, cfg["village"], names, warnings)
    stories, people, first_date = build(found, cfg, review, translations, warnings, known)

    try:
        with conn.cursor() as cur:
            used = {s["village_cfg"]["name"]: s["village_cfg"] for s in stories if s["village_cfg"]}
            database.resolve_villages(cur, list(used.values()), cfg["province"], first_date, warnings)
            for s in stories:
                s["village"]["id"] = s["village_cfg"]["id"] if s["village_cfg"] else None
            database.add_stories(cur, stories, people)
            added = database.added_villages(cur)
        new = [v for v in used.values() if v.get("new")]
        if args.dry_run:
            conn.rollback()
        else:
            conn.commit()
    finally:
        conn.close()

    write_json(args.output, stories)
    report = args.output / f"Site stories - Lao-English differences {date.today()}.docx"
    write_report(report, stories, added, skipped, [f"REFUSED {r}" for r in refused] + warnings)

    print(f"{'DRY RUN (rolled back): ' if args.dry_run else ''}{len(stories)} new stories, "
          f"{len(people)} participants in them")
    for s in skipped:
        print("SKIPPED", s)
    print(f"Villages added this run: {len(new)}" + "".join(f"\n  {v['id']}  {v['name']}" for v in new))
    for s in stories:
        if s["review_status"] != "reviewed":
            print(f"REVIEW {s['key']}: {s['review_status']}")
    for w in warnings:
        print("WARNING", w)
    print("Output:", args.output)
    for r in refused:
        print("REFUSED", r)
    if refused:
        sys.exit(f"{len(refused)} document(s) refused and not loaded.")


if __name__ == "__main__":
    main()
