# tblsite-editor

Edit `tblSite` in a browser, laid out like the SiteForm in QField: search, edit,
add, delete, and accept records loaded from tablets.

## Run it on your computer

```bash
pip install -r requirements.txt
python app.py          # http://127.0.0.1:3020
```

Sign in with a database user and password. Passwords are kept in memory only.

## Choosing databases

Without settings, only `mmap` on this computer is offered. To add others, copy
`servers.example.json` to `instance/servers.json` and edit it (no passwords in
it). Restart the app. The database server must also accept connections from the
machine running the app.

## History (optional, recommended)

The app works with or without these triggers on `tblSite`:

| Installed by | Gives |
|---|---|
| `../mmap-solr/database/2026-12-23_add_tblSite_last_modified.sql` | Earlier versions of changed records |
| `sql/01_history.sql` | Copies of deleted records, and who made each change |

Without them, saving and deleting are permanent, and the app says so on screen.
It then sets `Last_Modified` itself, so an older tablet record still cannot
overwrite a correction.

`sql/02_editor_account.sql` limits a database user to what the app needs.

## When the QField form changes

```bash
python import_form.py "PATH/TO/QGIS releases/mmap-vX.Y.Z"
```

This rewrites `form.json`. New fields also need a column in `tblSite` and a line
in `../mmap-solr/pipeline/tablet_to_postgres_columns.csv`.

## Tests

The database tests write to `tblSite`, so point them at a throwaway copy whose
name contains `test`, with the history scripts run on it:

```bash
TBLSITE_TEST_DB=tblsite_editor_test pytest
```

## Notes

- Edits reach the public site catalog only after `mmap-solr/update_mmap.sh` runs.
- Run it as a single process: sign-ins are held in memory.
- To run it on a server, see [DEPLOY.md](DEPLOY.md).
- Colors follow `infrared/configs/mmap-artifacts.toml`; the logo and favicon are copies of those in `pg-editor/static/img/`.
