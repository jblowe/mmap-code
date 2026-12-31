# pg-editor: a small web app to edit MMAP Postgres tables

A Flask app that:
- on login, loads each database's table/column metadata from a per-database
  *crosswalk* CSV (`instance/crosswalks/crosswalk-<dbname>.csv`), **introspecting
  the database and creating that file automatically if it does not yet exist**,
- shows a list of tables,
- for each table, provides:
  - **View**: paginated table view
  - **Edit**: add/update/delete records (tables with a `Record_No` column; others are view-only)
  - **Configure**: choose which columns appear in View/Edit
- **Introspect** (navbar): re-read the live schema and overwrite the crosswalk
  file on demand (e.g. after the schema changes).

## Run it on your computer

```bash
pip install -r requirements.txt
python app.py          # http://127.0.0.1:3010
```

Sign in with a database user and password.

## Choosing databases

Without settings, only `mmap` on this computer is offered. To add others, copy
`servers.example.json` to `instance/servers.json` and edit it (no passwords in
it). Restart the app. There is no free choice of host on the sign-in page, so a
visitor cannot use the app to connect to other machines.

## Saving

Only the fields you change are written. An empty value is shown empty; emptying a
field stores NULL. A save from the table view is all or nothing.

## Crosswalk files

The first sign-in to a database reads its tables and columns into
`instance/crosswalks/crosswalk-<dbname>.csv`, which is used from then on. **After
tables or columns change, press Introspect**, or pages of the changed tables show
a database error. Introspect overwrites the file, including column labels you
edited by hand. Tab-delimited files are also accepted.

## Listing a database's tables

`db_introspect.py` is a separate command-line tool, not used by the app. It prints
each table with its column and row counts, then every column, as tab-separated
text:

```bash
python db_introspect.py "postgresql://USER@localhost:5432/mmap" > mmap-schema.tsv
```

Keep the password out of the command line: put it in `~/.pgpass`.

## Notes

- Schema is `public` (`DEFAULT_SCHEMA` in `config.py`). Set `ALLOW_DELETES` there
  to `False` to forbid deleting.
- `Record_No` cannot be edited, and a new record gets it from the database. A table
  whose `Record_No` is not generated (`tblBells`, `tblMetHardness`) refuses new
  records.
- Column choices (**Configure**) are kept in `instance/table_config.json` and are
  shared by everyone.
- Passwords are held in memory only, so run the app as a single process.
  Restarting it signs everyone out; a sign-in also ends after 8 idle hours.
- After 10 failed sign-ins, that user is blocked for 15 minutes.
- Edits to `tblSite` are recorded or not by the database's own triggers (see
  `../tblsite-editor/README.md`, "History"). Other tables keep no earlier
  versions: saving and deleting are permanent.

## Tests

```bash
pytest
```

The tests in `tests/test_db.py` need a database and are skipped without one. They
work in a schema of their own, in a database whose name contains `test`:

```bash
createdb pgeditor_test
```

```bash
PGEDITOR_TEST_DB=pgeditor_test pytest
```

## Versions

The version is shown at the foot of each page. To release one, commit and push,
then on the Mac, in this folder, choose what kind of release it is:

```bash
./release.sh patch    # fixes                        1.0.0 -> 1.0.1
./release.sh minor    # new features                 1.0.0 -> 1.1.0
./release.sh major    # big changes in how it works  1.0.0 -> 2.0.0
```

It runs the tests, shows the changes and the new number, and after you answer
`y`, writes `VERSION`, commits, tags `pg-editor-vX.Y.Z`, pushes and makes a
page under *Releases* on GitHub. The first release, when there is no tag yet, is
the number already in `VERSION`. It does not deploy.

## Deploy on EC2 under Apache2

#### this is for the author's EC2 server, YMMV

Uses mod_wsgi, the venv in
`/home/ubuntu/venv`, HTTPS at the load balancer. The hostname in
`deploy/pg-editor.conf` is `pg-editor.johnblowe.com`; change it there if you want
another.

**This app can change and delete rows in every table the signed-in user can
reach.** Consider putting a WAF rule or Apache basic authentication in front of
it, and give people database user roles with no more rights than they need.

### Before you start

1. Commit and push, so the server can pull.
2. In Route 53, add a CNAME record for `pg-editor.johnblowe.com` with the value
   `lb.johnblowe-aws.com`, as for tblsite-editor. The load balancer's certificate
   (`*.johnblowe.com`) already covers it.
3. On DigitalOcean, the EC2 server must be among the database's "Trusted
   sources". Note the host and port.

### On the server, as `ubuntu`

```bash
cd
git clone https://github.com/jblowe/mmap-code.git ~/mmap-code   # or: git -C ~/mmap-code pull
```

```bash
~/venv/bin/pip install -r ~/mmap-code/pg-editor/requirements.txt
```

The venv is shared; pip leaves packages that already satisfy the requirements.

The app writes crosswalk files and column choices into `instance/`, so Apache's
user must be able to write there:

```bash
mkdir -p ~/mmap-code/pg-editor/instance
```

```bash
sudo chown ubuntu:www-data ~/mmap-code/pg-editor/instance && sudo chmod 2775 ~/mmap-code/pg-editor/instance
```

Create the server list, with the DigitalOcean details and no passwords:

```bash
nano ~/mmap-code/pg-editor/instance/servers.json
```

```json
[
  {"name": "Live (DigitalOcean)", "host": "YOUR-DO-HOST", "port": 25060, "dbname": "mmap", "sslmode": "require"}
]
```

### Apache

```bash
sudo cp ~/mmap-code/pg-editor/deploy/pg-editor.conf /etc/apache2/sites-available/
```

```bash
sudo mkdir -p /var/log/apache2/pg-editor
```

```bash
sudo a2enmod rewrite wsgi && sudo a2ensite pg-editor
```

```bash
sudo apachectl configtest && sudo systemctl restart apache2
```

A restart interrupts the other sites on the server for a few seconds.

### Check

1. `https://pg-editor.johnblowe.com/` shows the sign-in page, with the version at
   the foot.
2. Sign in, open a table, open a record and press Save without changing
   anything: it should say "Nothing had changed."
3. If a page shows an error, look in `/var/log/apache2/pg-editor/`.

### Database users

Sign-in uses database users. `doadmin` works. For a user who may edit everything
in `public`, connected as an administrator:

```sql
CREATE ROLE "name" LOGIN;
GRANT USAGE ON SCHEMA public TO "name";
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO "name";
```

then set a password with `\password "name"`. Tables created later need the grant
again. A tblsite-editor user can sign in, but only reaches the tables that
account was given.

### Updating

```bash
git -C ~/mmap-code pull && touch ~/mmap-code/pg-editor/app.wsgi
```

The `touch` reloads the app. Everyone has to sign in again. If `deploy/pg-editor.conf`
changed, copy it again and restart Apache.
