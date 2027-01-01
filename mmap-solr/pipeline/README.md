# update_mmap.sh pipeline

Nightly job (run from EC2, orchestrated by `../update_mmap.sh`) that:

1. Builds photo derivatives (thumbnails) from originals, and moves aside the
   ones left behind when originals are moved or renamed.
2. Loads new tablet GIS survey CSVs into the Postgres `tblSite` table.
3. Reloads the `mmap-artifacts` Solr core from Postgres.
4. Reloads the `mmap-sites` Solr core from Postgres + the derivative photos.
5. Regenerates the Site Catalog (`site_report.html`) from the `mmap-sites` data.
6. Prints the catalog to `site_report.pdf` (`make_catalog_pdf.py`). This needs
   Google Chrome or Chromium (set `CHROME` if it is somewhere unusual); without
   one, the step is skipped. On EC2 also install `fonts-noto-core`, for Lao and Thai.

All scripts here assume they're invoked with the working directory set to
`mmap-solr/` (the parent of this directory) — that's what `update_mmap.sh`
does, and it's also how outputs (`mmap-sites.csv`, `site_report.html`,
`solr_data/`, etc.) end up at the `mmap-solr/` top level. If you run a step
by hand, `cd` to `mmap-solr/` first and invoke it as `./pipeline/<script>`.

## Requirements

- `CONNECT_STRING` env var: a Postgres connection string, e.g.
  `postgresql://user:pass@host:5432/mmap`
- Solr running on `localhost:8983` with cores `mmap-public` (artifacts) and
  `mmap-sites`
- `psql`, `perl`, `curl`, ImageMagick (`convert`/`magick`), `python3` with
  `psycopg` (v3, or `psycopg2` as a fallback)
- The Postgres view `sites_for_report` must already exist — see
  `sites_for_report_view.sql` for its definition (this doesn't get run
  automatically; it documents what the view should look like when it needs
  to be recreated after a schema change)

## Steps, in pipeline order

| Step | Script | Notes |
|---|---|---|
| 1 | `build_derivatives.sh` | `./pipeline/build_derivatives.sh ORIGINAL_DIR DERIVATIVES_DIR`. `--clean`, `--size`, `--quality`, `--dry-run` supported. An existing derivative is remade only if its original was written after it. Folders named `Old-*` are skipped, and the site photo and database review ignores them. Derivatives are turned upright and carry the original's metadata (needs ExifTool). To remake them all, set their dates back (`find DERIVATIVES_DIR -type f -exec touch -m -d 2000-01-01 {} +`) and run the pipeline. |
| 1a | `clean_derivatives.py` | `python3 pipeline/clean_derivatives.py PHOTO_DIR [--dry-run]`. Moves every derivative that has no original at its path (the photo was deleted, moved, renamed or replaced in `sites/`) to `PHOTO_DIR/derivatives-removed/`, so the catalog follows `originals/`. Nothing is deleted; to undo, restore the original. Stops without moving anything if `originals/` has no images or there are more than `--max-moves` (1,000). |
| 2 | `load_tablet_gis.sh` | `./pipeline/load_tablet_gis.sh FOLDER "$CONNECT_STRING" pipeline/tablet_to_postgres_columns.csv [--dry-run]`. Runs `load_tablet_sites.py`; see "Tablet records" below. |
| 3 | `reload_artifacts_core.sh` | `./pipeline/reload_artifacts_core.sh mmap`. Reads `sql-generator/solr_sql/*.sql` (see `../sql-generator/README.md` for how those are generated/maintained, and for what gets loaded). `add_analysis_fields.py` adds analysis fields to object records before they are posted. |
| 4 | `reload_sites_core.sh` | `./pipeline/reload_sites_core.sh DERIVATIVES_DIR`. Queries `sites_for_report`, walks the derivatives tree, merges with `merge_sites_and_photos.py`, loads via `load_sites_into_solr.sh`. |
| 4a | `export_stories.py` | `python3 pipeline/export_stories.py "$CONNECT_STRING" > mmap-stories.json`. The village interviews loaded by [`site-stories`](../../site-stories/); empty if the database has no story tables. |
| 5 | `generate_site_catalog.py` | `python pipeline/generate_site_catalog.py mmap-sites.csv <local\|aws> [mmap-stories.json [derivatives]]`. With the derivatives folder, each photo's metadata shows on hover, and in the "all images" pages behind a button. Every photo shows a rating of five stars, gold up to what it was given in photo-tagger. Each group of photos is ordered by rating, then file name, so the four shown are the best rated. Sites with a story get an "open story" link and a "story" link in the alphabetical table of contents. `local` points image URLs at `mmap-sites.localhost:8000`; `aws` points at the production image host. |
| 6 | `make_catalog_pdf.py` | `python3 pipeline/make_catalog_pdf.py site_report.html <derivatives> site_report.pdf`. Prints with headless Chrome, using the page's print styles: two photo types per site, no stories. Photos are read from the derivatives folder, not the password-protected image server. |

## Site photo and database review

The last step of the pipeline, `validate_database.py`, writes
`reports/site_photo_and_database_review_<date>.md` and `.txt` (not in git; one
pair a day, kept). On EC2 they are also copied to Box,
`MMAP-Laos/MMAP/Luang Prabang/MMAP2026/MMAP2026-2027team/`. It changes no data. To run it by itself: `./update_mmap.sh --validate`.

It opens with what is in `users/`, `originals/` and `derivatives/`, what did
match (photos, folders and database rows), and the authors, subjects and sites
in use. The findings follow.

The first finding, agreement between database and photo folders, compares the
folders of `originals/` with `tblSite` and the subject list character for
character.

It checks site names used by other tables, village names, names that should be
unique, how image folders match sites and `IMAGE_TYPES`, `originals/`
against `derivatives/` on the machine it runs on, and which folders still rely
on a workaround in `reload_sites_core.sh`. A derivative with no original at the
same path is matched by content, not file name, since cameras reuse names. What happens to each image is
read from `mmap-site-photos.csv`, so it is as fresh as the last sites reload.

## Nightly photo run

`../nightly_photos.sh` (EC2; run it before `update_mmap.sh`) manages the photos
kept in Box under `MMAP-Laos/SitePhotos/`:

| Folder | What it is |
|---|---|
| `users/<year>/<name>/<any folder>/` | Each person's own uploads, classified where they are. The first level (such as `2025-2026 photos downloads`) can be named anything and is ignored; a name under several of them is one person. Copied to `PHOTO_DIR/user_photos/`. |
| `sites/<date site>/<type>/` | The master. `PHOTO_DIR/originals/` is a copy of it. |
| `Old/` | The former `Old-*` folders. Not used. |

A photo is copied into `sites/` when it has all of:

| Field | Tag | Must be |
|---|---|---|
| Author | Authors / Artist | filled in; a name not in `photo-pipeline/mmap-names.toml` is reported |
| Title | Title | a `Site_Name` in `tblSite` |
| Subject | Subject | one of `IMAGE_TYPES`, except `Misc` and `Artifacts` |
| Date | Date taken | filled in, except for `Studio bag shot` and `Studio artifact shot`; it need not be the date of the site visit |

Names must match exactly, including case. The folder date comes from `Site_Date`.
The first run leaves every picture already in `sites/` where it is; only a later
change to its metadata in `users/` moves it.

Other copies of the same picture in `sites/` (compared by image data, so tags and
file names do not matter) are moved to `MMAP-Laos/SitePhotos-replaced/<run>/`.
A different picture with the same name gets `_2`. Nothing is copied when two
people give one picture different metadata. Once copied, a photo is left alone
until its metadata in `users/` changes, so a correction made in `sites/` stays;
what has been copied is recorded in `PHOTO_DIR/nightly-photos-state.json`.

```
./nightly_photos.sh --dry-run   # report only; Box and originals/ are not changed
./nightly_photos.sh             # do it
```

The report, site photo activity, is `reports/site_photo_activity_<date>.md` and
`.txt`, copied to the same Box folder as the review (not on a dry run). A run stops rather
than remove or set aside more than 1,000 files; `--max-changes` raises that.
It needs ExifTool (`apt install libimage-exiftool-perl`) and `rclone` with a
remote called `box`. Tests: `python3 -m unittest test_nightly_photos`, in
this folder.

## Running components locally (surrogates)

`../update_mmap.sh` runs on a laptop too, and updates the same **live** database
as EC2. Restore live to localhost by hand when you want the local copy current.

Without `/mnt/images` it uses `~/image_repos/LaosPhotos`,
`~/image_repos/MMAP_GIS_data` and local image links. Set `CONNECT_STRING` (and
any folder overrides) in `../update_mmap.local`, which is not in git; see the
top of the script. Keep the password in `~/.pgpass`.

```
./update_mmap.sh --dry-run    # what would the tablet load do?
./update_mmap.sh              # everything
```

You can also run the steps one at a time:

- `build_derivatives.sh` just needs a local `originals/` tree and ImageMagick.
- `reload_sites_core.sh` / `reload_artifacts_core.sh` need `CONNECT_STRING`
  pointed at a reachable Postgres (a tunnel or local copy) and a local Solr.
- `../ops/sync_from_ec2.sh` pulls the built derivatives tree and the last
  `mmap-sites.csv` down from the EC2 box for local testing without rerunning
  the whole pipeline.

## Superseded docs

The original operational notes this README consolidates are kept, unedited,
in `../other/db-migration-notes/*.orig` for reference.

## Tablet records

`load_tablet_sites.py` reads each CSV export in the folder and matches columns
by the mapping file. Each run prints what it did and why; try `--dry-run` first.

A record is **the same site** as an accepted row when the name (ignoring case
and spaces), the place (within 50 m) and the date recorded all agree. Then:

- if its `Last_Modif` is later than the row's `Last_Modified`, it **replaces**
  the row. Columns present in the file are taken as they are, so clearing a box
  clears it in the database. `Initial_Date` is never cleared.
- otherwise, or with no `Last_Modif`, it is **ignored** (and reported).

A record that matches no row is added, with `Load_Status` set:

| Status | Meaning |
|---|---|
| `new` | No match found. Shown in the Site Catalog and search. |
| `duplicate` | Same name, similar name within 1 km, within 50 m, or same site on another date. Hidden. |
| `invalid` | No name, or no coordinates in Laos or Thailand. Hidden. |

Names that differ only in a final number, letter or Upper/Lower/North/South/
East/West ("Tham Viet A" and "Tham Viet B") are taken to be separate sites,
however close; the run says so when they are within 50 m.

To accept a row, empty its status. To reject one, **leave it marked; do not
delete it**, or it is loaded again on the next run.

A change made by hand in the database stamps `Last_Modified`, so an older tablet
record cannot undo it. A tablet edit made later still replaces the whole record.
Earlier versions are kept in `tblSite_history`:

```sql
select replaced_at, old_row from "tblSite_history" where "Record_No" = 1 order by 1 desc;
```
