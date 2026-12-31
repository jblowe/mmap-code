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
the photographer's folder (case does not matter).

**`mmap-names.toml` is now edited by hand**, with headings for staff, past
authors, legacy names and cameras. Add a name to both files. The `.txt` is what
`process_photos.py` reads; the `.toml` is what the nightly run, `photo-tagger`
and `apply_metadata.py` read. `names_to_toml.py` refuses to overwrite it.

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

### Backfilling metadata on photos already in `sites/`

A one-time job: add Author, Title and Subject to the older photos in Box
`MMAP-Laos/SitePhotos/sites/`. It is separate from `process_photos.py` (which
files new downloads) and from the nightly run (`../mmap-solr/nightly_photos.sh`).

`apply_metadata.py` does it. Without `--write` it only reports, and changes
nothing:

```bash
python3 apply_metadata.py review-metadata.csv
```

```bash
python3 apply_metadata.py review-metadata.csv --folder "2005_03_18 Ban Sang Hai - near" --write
```

```bash
python3 apply_metadata.py review-metadata.csv --all --write
```

It writes what it did, or would do, to `apply-report.csv`. Tests:
`python3 -m unittest test_apply_metadata`.

**Status, 2026-12-30:** one folder, `2005_03_18 Ban Sang Hai - near` (87 photos),
was written first, then the rest: 3,988 photos in all, synced to `originals/`
and checked. Three folders being edited at the time were left: `2009_02_11 Ban
Don Kang west 1`, `2009_02_13 Ban Don Kang South` and `2009_02_14 Ban Don Kang
west 2`. Before writing them, sync, re-read `originals/` and rebuild the review
file.

#### Input

`review-metadata.csv`, one row per photo, reviewed by hand. It and the analysis
that produced it are kept outside this repository, so give the script the path to
your copy.

The analysis compared the photos in `originals/` with an earlier copy of them on
an external drive, matching on file name, size, date taken and camera (a name
alone is never enough). About 10,900 of 11,650 files had a copy there, which
helped show who had taken them. The review file has 4,823 rows, 4,129 of them
with an Author. Where only the camera could be told, the Author is a camera name
such as `MMAP_A_2005` (2,506 rows).

| Column | Meaning |
|---|---|
| `original_path` | the photo, below `sites/` |
| `author`, `title`, `subject` | what to write; blank means leave it alone |
| `author_now`, `title_now`, `subject_now` | what the photo had when the file was made |

A blank field in a photo is filled. A value already there is replaced only if
the row gives a new one and the photo still has the value shown in `*_now`.
Every `author` must be a name in `mmap-names.toml`, or the run stops.

| Field | Tags written |
|---|---|
| Author | XPAuthor, Artist, XMP Creator |
| Title | XPTitle, XMP Title |
| Subject | XPSubject |

#### How it runs

On EC2, a batch of site folders at a time:

1. Compare Box `sites/` with `originals/`, and choose the folders to leave out.
2. Copy the batch from Box to a staging folder.
3. Write the tags with ExifTool, keeping the file date, and check that the image
   data is unchanged.
4. Upload to Box. The versions replaced go to `SitePhotos-replaced/<run>/`.
5. The nightly run copies the changes to `originals/` and rebuilds
   `mmap-solr/site_report.html` on EC2. It does not publish it: the published
   Site Catalog changes only when that file is copied over
   `/var/www/html/site_catalog.html`.

Start with one site folder and check it in the catalog before doing the rest.

#### Leaving people's edits alone

People keep working in Box while this runs, so:

- A site folder is skipped entirely if anything in it was added, changed, moved
  or removed since the last nightly run.
- `--skip "<site folder>"` leaves out a folder someone says they are working on,
  even if nothing has changed there yet.
- Tags are read from the current Box copy, not from the review file.
- Before every 20 files uploaded, the folder is listed again. If anything in it
  has changed, the rest of that folder is left.
- Skipped files are listed. Running again later picks them up.

Two cases it cannot prevent. A change saved in the moment between the last check
and the upload is replaced (the person's version is in `SitePhotos-replaced/`).
Someone who downloaded a photo before the run and uploads it afterwards replaces
the tagged file; their change stands, and a later run fills the tags again.

Do not run it across the nightly run, at 00:00 UTC (4 pm Pacific in winter).
