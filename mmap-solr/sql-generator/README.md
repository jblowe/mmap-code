# mmap-artifacts SQL generator

This is *not* run by `update_mmap.sh`. It's the tooling that keeps
`solr_sql/*.sql` up to date — the one-SELECT-per-subtable queries that
`pipeline/reload_artifacts_core.sh` reads directly when it refreshes the
mmap-artifacts Solr core.

1. `generate_artifact_subtable_sql.py` (was `crosswalk.py`) connects to Postgres,
   looks up the columns on each subtable in `joined_tables`, and writes one
   `SELECT am.*, ... FROM "tblArtifact_Master" am JOIN "<subtable>" ...` query
   per table into `solr_sql/`.
2. `pipeline/reload_artifacts_core.sh` reads `sql-generator/solr_sql/${table}.sql`
   directly for each table listed in `pipeline/artifact_subtables.sh` — there is
   no separate "fetch" step anymore. (An older intermediate step,
   `get_tables.sh`, is no longer wired into the pipeline; it's parked in
   `../other/possibly-superseded/`.)

`solr_sql/` is checked into the repo rather than treated as a build artifact.
`tblArtifact_Master.sql` and the two `extract-mmap*.sql` files in it aren't
produced by the generator.

Edit the connection block at the top of the generator before running it. It
writes the `.sql` files into the current directory.

```bash
# regenerate the per-subtable SQL
cd sql-generator/solr_sql && python ../generate_artifact_subtable_sql.py

# reindex mmap-artifacts (run from the mmap-solr/ top level)
CONNECT_STRING="postgresql://..." ./pipeline/reload_artifacts_core.sh mmap
```

## Rules for what gets loaded

- Where the main table and a subtable share a column (ignoring case), the main
  table wins: the subtable's column is left out of its query.
- Artifacts with no record in any listed subtable are loaded from the main
  table alone, with `record_status_s` = `incomplete` (all others are `ok`).
- `tblPrehistoric_Metal` and `tblPrills` are not loaded for now: they have no
  columns of their own.
- Each document is one artifact. An artifact in several listed tables keeps
  the record loaded last. The analysis tables are listed first, so the record
  describing the object wins, and `pipeline/add_analysis_fields.py` adds the
  analysis fields to it. A value in the object record is never replaced; where
  two analysis tables disagree, the later one in the list wins.
- `corrosion` from the analysis tables is loaded as `analysis_corrosion_s`,
  because it means something else than `corrosion_s` on the object record.
- Several rows for one artifact in an analysis table become one, with differing
  values joined by `; `. For pot locations there is one `potloc_*` field per
  place on the pot, listing the characteristics seen there. Characteristics
  recorded as not observed are left out.

## Known incompleteness (flagged, not yet resolved)

- `../other/possibly-superseded/extract-mmap.sql` (a single big joined-query
  alternative to the per-table approach) references subtables that appear in
  neither `pipeline/artifact_subtables.sh` nor `solr_sql/`:
  `tblStoneADZE_BCorig`, `tblStoneAdzesMMAPorig`, `tblStone_CoresOld`,
  `tblelemental-Cu`.
- `add_artifact_subtable_indexes.sql` (was `add_index.sql`) indexes
  `"BC Artifact Inventory"` and 40 `tblX` tables on `MMAP_Artifact_ID`, but
  that table list doesn't exactly match `pipeline/artifact_subtables.sh` either.

These mismatches predate this reorganization — flagging them here rather than
guessing at a fix.
