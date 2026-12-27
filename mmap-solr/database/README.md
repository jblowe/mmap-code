# Database changes

One-off SQL scripts for the `mmap` database, run by hand with `psql`. Take a
backup first. Run them in this order:

| Script | What it does |
|---|---|
| `2026-12-22_update_tblSite.sql` | Revised site and village names, districts and provinces. Keeps a copy of the old table as `tblSite_backup_20261222`. Stops without changing anything if an old name is not found. Run once. |
| `2026-12-22_update_other_tables.sql` | The same site renames in the artifact and bag tables. Run once, after the one above. |
| `2026-12-22_add_tblSite_form_columns.sql` | Adds columns for the newer QField form fields. Safe to repeat. |
| `2026-12-23_add_tblSite_load_columns.sql` | Adds `Load_Status` and `Load_Hash` for the tablet loader. Safe to repeat. Then run `../pipeline/sites_for_report_view.sql`. |
| `2026-12-23_add_tblSite_last_modified.sql` | Fills empty `Last_Modified` from the date recorded, and adds `tblSite_history` and the trigger that stamps hand edits. Safe to repeat. |

```bash
psql -v ON_ERROR_STOP=1 -h HOST -p PORT -U USER -d mmap -f SCRIPT.sql
```

Put the password in `~/.pgpass` (mode 600), never in this repository.

Run the column script before using the updated
`pipeline/tablet_to_postgres_columns.csv`, or the tablet load will fail.

`../pipeline/sites_for_report_view.sql` recreates the view behind the Site Catalog.

`2026-12-27_unique_site_names.sql` makes `Site_Name` and `Site_Short` unique in
`tblSite`. Rename duplicates first; it changes nothing while there are any.
