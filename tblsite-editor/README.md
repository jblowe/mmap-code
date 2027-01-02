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

## No two sites with one name

`../mmap-solr/database/2027-01-01_lookalike_names.sql` makes site names and
short IDs unique, ignoring case (and, for names, spaces and punctuation). With
it installed, saving a name or short ID that another site has is refused, with a
message naming that site.

## Stories as Word documents

**Write all stories to Box**, at the foot of a story page, makes one `.docx` per
story, Lao then English, and puts them in
`MMAP-Laos/MMAP/Luang Prabang/SiteStoriesExported`, named after the village in
Lao. Files of the same name are replaced (Box keeps the earlier versions), so
treat them as output: edit the stories here, not there.

The same run then makes `00 MMAP village stories.docx`, one book of all the
stories in Lao alphabetical order, with a title page, contents, introduction and
an index of proper names. When Word asks to update the fields, answer **Yes**:
that puts the page numbers into the contents and the index. The names are marked in the text
with Word index entries, so after editing the book, updating the fields rebuilds
the index.

The files name no fonts and embed none: Word uses its own defaults and a Lao
font on the computer that opens them, so line and page breaks can differ a
little from one computer to another.

All its wording and headings are in `export_text.py`. No names of people or
places are kept in the code or in a file: each export finds them again, in the
database (every village, site, district, province, participant and ethnic group)
and in the stories, from the words that go with a name ("Mr", "Tham", "River", ຖໍ້າ, ທ່ານ).
Make corrections here, in the editor, never in the Word files: every export
builds the book again from the database. Expect the index to miss some names and
to list some wrongly, Lao ones especially; where the data is right, that takes a
change to the rules in `export_book.py`.

The button appears only
where the upload script is installed (see [DEPLOY.md](DEPLOY.md)).

## Versions

The version is shown at the foot of each page. To release one, commit and push,
then on the Mac, in this folder, choose what kind of release it is:

```bash
./release.sh patch    # fixes                        1.0.0 -> 1.0.1
./release.sh minor    # new features                 1.0.0 -> 1.1.0
./release.sh major    # big changes in how it works  1.0.0 -> 2.0.0
```

It runs the tests, shows the changes and the new number, and after you answer
`y`, writes `VERSION`, commits, tags `tblsite-editor-vX.Y.Z`, pushes and makes a
page under *Releases* on GitHub. It does not deploy: see [DEPLOY.md](DEPLOY.md).

## Stories

A site's village is picked from `tblVillage` and stored as `Village_ID`; a story belongs to a
village the same way. A site has a "story" link in the list if its village has a story; stories
of villages with no site are listed after the sites. It opens the Lao
and English text side by side,
with the interview date, notes and the people interviewing and interviewed. A person
is stored once, so a change to them shows in every story they are in. Interviewers
and informants can be added (someone new, or someone already known) and removed.
Removing a person who is in no other story deletes them, with no history. Tick **Reviewed** when both texts are approved.
The tick needs one column, added once per database:

```bash
psql -d mmap -f sql/03_story_reviewed.sql
```

Story edits have no history: saving overwrites for good. And
`../site-stories/import_stories.py` empties and reloads the story tables, so
**running it again on the same database discards everything edited here**, the Reviewed ticks included.

## History (optional, recommended)

The app works with or without these triggers on `tblSite`:

| Installed by | Gives |
|---|---|
| `../mmap-solr/database/2026-12-23_add_tblSite_last_modified.sql` | Earlier versions of changed records |
| `sql/01_history.sql` | Copies of deleted records, and who made each change |

Without them, saving and deleting are permanent, and the app says so on screen.
It then sets `Last_Modified` itself, so an older tablet record still cannot
overwrite a correction.

## Database users

Each person signs in with their own database user. That name is recorded with
their changes (if `sql/01_history.sql` is installed).

Connect as an administrator. `HOST`, `PORT` and the password are under
"Connection details" in the DigitalOcean control panel; keep the password in
`~/.pgpass` (mode 600), never in this repository.

```bash
psql "host=HOST port=PORT dbname=mmap user=doadmin sslmode=require"
```

### Create a user

At the `psql` prompt, from this directory (change the name):

```
\set editor new_name
CREATE ROLE :"editor" LOGIN;
\i sql/02_editor_account.sql
\password :"editor"
```

`sql/02_editor_account.sql` limits the user to what the app needs: read, add,
change and delete sites, read and add history, read and correct stories, and add and remove the people in them. A new user cannot sign in
until a password is set.

### Set or reset a password

```
\password "name"
```

It asks twice and does not show what you type. **Keep the double quotes**:
without them `psql` lowercases the name, so `nitixay_NTX` is not found. Names
are case-sensitive at the app's sign-in too. A user can change their own
password by connecting as themselves and typing `\password`. After a change,
they must sign out of the app and sign in again.

### Remove a user

To block sign-in but keep the user: `ALTER ROLE "name" NOLOGIN;`
(`LOGIN` restores it). To delete the user:

```sql
REVOKE ALL ON "tblSite", "tblSite_history", "tblStories", "tblStorySites",
  "tblStoryParticipants", "tblParticipants", "tblVillage" FROM "name";
REVOKE USAGE ON SCHEMA public FROM "name";
DROP ROLE "name";
```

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
- Each sign-in keeps one database connection open, which the server closes after
  5 idle minutes. A small database allows few connections (22 usable on ours).
- What the database has (columns, triggers, permissions) is looked up at most every
  5 minutes; sign out and in to see a change at once.
- `python timing.py DATABASE_USER` times the pages on the server it runs on.
- Run it as a single process: sign-ins are held in memory. So restarting it (a
  redeploy) signs everyone out; someone who then saves is asked to sign in, and
  what they typed is put back in the same browser tab.
- To run it on a server, see [DEPLOY.md](DEPLOY.md).
- Colors follow `infrared/configs/mmap-artifacts.toml`; the logo and favicon are copies of those in `pg-editor/static/img/`.
