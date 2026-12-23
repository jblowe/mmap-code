### mmap-solr

Maintains two things for MMAP:

1. **The Site Catalog** — `site_report.html`, a standalone HTML report of
   every site with photos and metadata.
2. **Two Solr cores** — `mmap-artifacts` (artifact records) and `mmap-sites`
   (site records + photos), which back the MMAP search site.

Both are produced by the nightly `update_mmap.sh` pipeline, which runs on the
EC2 server. A second pipeline (not in this repo) handles a related but
separate process.

#### Layout

- **`update_mmap.sh`** — the orchestrator; run this (or its individual
  steps) to do the actual work.
- **`pipeline/`** — every script `update_mmap.sh` calls, in pipeline order.
  Start with [`pipeline/README.md`](pipeline/README.md).
- **`sql-generator/`** — maintenance tooling for the per-subtable SQL that
  `pipeline/reload_artifacts_core.sh` reads. Not run nightly; run by hand
  when the artifact schema changes. See
  [`sql-generator/README.md`](sql-generator/README.md) — it also documents
  a known incompleteness in how that SQL is generated.
- **`ops/`** — operational scripts/notes for the EC2 box and for pulling
  data down to a laptop for local testing.
- **`other/`** — everything in this directory that *isn't* part of the
  above two functions: side experiments, superseded scripts, one-time
  migration notes, and reference snapshots. Nothing in here is deleted,
  just parked. See [`other/NOTES.md`](other/NOTES.md).

#### Generated files

`mmap-sites.csv`, `mmap-sites.fields.txt`, `site_report.html`,
`files-to-convert*.txt`, and `solr_data/` are pipeline outputs, not source —
see `.gitignore`.

#### Historical note: renaming photo folders (December 2026)

Some site names in `tblSite` were revised, and the photo folders
(`YYYY_MM_DD <site name>`) have to match the database exactly.
`ops/rename_site_folders.sh` renames them; the old-to-new list is inside the
script, so add to it before using it again.

```bash
ops/rename_site_folders.sh TOPDIR           # dry run, changes nothing
ops/rename_site_folders.sh --apply TOPDIR   # rename, and write a log here
```

On Windows use `ops/rename_site_folders.ps1` (same name list; keep the two in step):

```powershell
powershell -ExecutionPolicy Bypass -File rename_site_folders.ps1 E:\          # dry run
powershell -ExecutionPolicy Bypass -File rename_site_folders.ps1 E:\ -Apply   # rename
```

Status:

- MacBook (`~/image_repos/LaosPhotos`): done 2026-12-22 (89 folders).
- WEH drive ("My Passport"): **not done** (see dry run before applying). The drive is
  NTFS, which macOS mounts read-only. Run the PowerShell script on a Windows
  machine.
- EC2 (`/mnt/images/LaosPhotos`): **not done**. Rename `originals` and
  `derivatives` together, before the nightly job next runs.

Also check `pipeline/load_tablet_gis.sh`: it recognizes existing sites by
`Site_Name` only, so tablet files that still use old names would add renamed
sites a second time.
