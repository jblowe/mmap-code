### photo-pipeline

Files the photos that team members download into their own folders into the
`originals` tree, filling in missing metadata (see *MMAP New photo protocols*).

```bash
python3 process_photos.py "INPUT_DIR" "ORIGINALS_DIR" --dry-run
python3 process_photos.py "INPUT_DIR" "ORIGINALS_DIR" > report.txt
```

`INPUT_DIR` has one folder per photographer, with any folders below it.
Each new photo is copied to `ORIGINALS_DIR/YYYY_MM_DD Site_Name/Subject/`.
Input files are never changed.

#### Requirements

Python 3 with `psycopg` or `psycopg2`, and `exiftool`. The database is read
(never written) using `--connect`, or `CONNECT_STRING`, or the one in
`../mmap-solr/update_mmap.local`. Keep the password in `~/.pgpass`.

#### What gets filled in

A value already in a photo is kept, and copied to the other tags for that field
if they are blank. The one exception is a title that names no site of that day
(see below).

| Field | Tags | If blank |
|---|---|---|
| Author | Artist, XPAuthor, XMP Creator | full name for the folder, from `mmap-names.txt` |
| Title | XPTitle, XMP Title, ImageDescription | site name from `tblSite`, see below |
| Subject | XPSubject | `subject.py` (a stub: "General view") |
| Date taken | DateTimeOriginal | from the file name |

A blank title is filled from the sites recorded that day: the only one; else
one within 300 m of the photo's GPS position; else the one whose site form
photo is closest in time. The last is a guess, often wrong, and is listed in
the warnings as `CHECK`.

The site folder uses the database spelling when the title names a site of that
day, allowing small typos. Otherwise the site is looked for among that day's
sites, and if found the title in the copy is replaced and reported:

1. sites with all the title's words in their names ("Tham Sua": "Tham Pha
   Sua"). If there are several ("Tham Khong 1", "2", "3"), the one within 300 m
   of the GPS position, else the closest in time (`CHECK`);
2. else sites in the village the title names, chosen among in the same way;
3. else a site within 300 m of the GPS position;
4. else a single clearly similar spelling (`CHECK`).

A village title may be replaced by a site some way off; the report gives the
GPS distance when the photo has one.

If none is found the title is kept and used as the folder name, with a warning:
fix these before publishing, as the Site Catalog matches folders to the database
by site name alone. Misspelled subjects are corrected in the folder name only.

#### Names

`mmap-names.txt` has one full name per line. The first word must be the name of
the photographer's folder (case does not matter). `python3 names_to_toml.py`
rewrites `mmap-names.toml` from it.

#### Adding photos later

Run the same command again. `ORIGINALS_DIR/.processed.tsv` records each input
file by its contents, so only new ones are processed, even if the copies have
since been renamed or moved. To process a photo again, delete its line there.
Nothing in `ORIGINALS_DIR` is overwritten: a second photo with the same name
gets `_2`.

#### Tests

```bash
python3 -m unittest
```
