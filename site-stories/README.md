# site-stories

Imports the village interview documents (.docx, Lao and English) into the MMAP database.

```bash
python3 import_stories.py --dry-run   # writes the output files, leaves the database unchanged
                                      # (add --output DIR to keep the last real run's files)
python3 import_stories.py             # adds new stories to the local `mmap` database
python3 -m unittest discover -s tests
```

Options: `--source` (document folder, defaults to the Box "Site Stories to load" folder),
`--dsn` (default `dbname=mmap`), `--output`, `--review`, `--translations`. Needs `requirements.txt`.

## Where to run it

Only on a computer that can read the Box folder of story documents and has `local/review.toml`.
It is not part of `update_mmap.sh`, which only reads the story tables from its database to add
story links to the Site Catalog. For those links to appear in the published catalog, load the
live database with `--dsn` (keep the password in `~/.pgpass`).

## What a run does

- Reads every `.docx` that holds an interview. Where two files have the same name apart from
  "bilingle", "_jw" or "_edit", the newest is used.
- Reads two forms of document: the 2025 site stories and the village stories of December 2026.
  Stored are: settlement history, archaeological sites, sites surveyed and evidence.
- **Refuses a document with text under "modifications", "chance finds" or "observations"**, in
  either language: those are no longer stored. Move the text in the document and run again.
  The bare headings are fine. The other documents of the run are still loaded.
- **Adds only new stories** to `tblStories`, `tblParticipants`, and
  `tblStoryParticipants`, in one transaction. A story belongs to a village (`Village_ID`);
  the sites of that village show it. A document whose story is already in the database
  (same name, apart from "bilingle", "_jw" or "_edit") is skipped, so corrections made in
  `../tblsite-editor` are kept. To correct a loaded story, use the editor.
- A person already in the database is reused; only their empty fields are filled.
- After loading, move the documents to "Site Stories already loaded" yourself.
- Adds villages listed in `stories.toml` that are missing from `tblVillage` (never removes one;
  it only fills in a missing Lao name). Added rows have a `Comments` value starting "Added by site-stories import".
- Writes, in `output/` (gitignored): one JSON file per new story, and
  `Site stories - Lao-English differences <date>.docx` covering the stories of that run.

## When new stories arrive

1. Run with `--dry-run` and read the warnings.
2. A new village goes in `stories.toml` (name and Lao spelling); site names that differ from
   the filename go there too.
3. Compare the Lao and English text and record differences in `local/review.toml`, with the
   `text_hash` printed by the run. Until then the report lists the story as needing review:
   the script's own checks find missing sections, dates, ages and counts, not differences
   in meaning.
4. See "Translation" below for stories, or fields, with no English.

## Translation

Any field that has Lao but no English is translated by the Claude API (`claude-opus-5-6`) and
added to `local/translations.toml`, one section per filename. Fields already in that file are
never translated or overwritten again, so correct them there. Delete a field to have it redone.

- **Key:** `mmap-solr/ANTHROPIC_API_KEY` (ignored by git) or `$ANTHROPIC_API_KEY`. Each new story
  is a small charge.
- **What is sent:** the untranslated Lao, informants' names, roles and ethnicity, the glossary,
  and known spellings of names. `--no-translate` sends nothing.
- **Dry runs translate too** (the result is kept, so it is paid for once).
- **Glossary:** edit `glossary.toml` for terms and spellings (no names of people: it is public).
- The database and the catalog say the English is an unchecked machine translation until the
  story's section has `checked = true`.
- If a document's Lao changes after translation, the run warns; it does not overwrite.

`local/` is gitignored because this repository is public. It is the only copy of the review
notes and translations, so back it up.
