### photo-tagger

A small desktop app for Windows 11 (it also runs on a Mac) that writes Author,
Title (site), Subject and Date into photos.

#### Using it

Drop photos or folders on the window (or on the desktop shortcut). Check the
table, press **Save to folder…**, and choose or create a destination folder.

```
destination/
  2026_12_12 Tham Khong 2/
    General view/
  Unclassified/
```

A photo goes to `YYYY_MM_DD Site_Name/Subject` when it has an author, a date, a
site listed for that date and a subject from the list; otherwise to
`Unclassified`. The table shows where each will go. To finish later, drop the
`Unclassified` folder (or the whole destination) on the app and save to the same
destination: photos already filed there are moved, not duplicated. All others
are copied, and the originals are never changed. A photo already inside a
`date Site` folder of the destination is never moved to `Unclassified`: it moves
only once it is fully classified. Nothing is overwritten; a
different photo with the same name gets `_2`. Saving into a folder that already
has photos merges with it, and warns first if any of them has the same name as
one being saved, in whatever subfolder.

* **Author** shows the short name; the full name in Latin, Lao and Thai is
  written into the photo. A **red** outline means the photo already names
  someone else, or spells the name differently.
* **Title** is filled from the photo if it has one; else when there was only one
  site that day, or one within 300 m of the photo's GPS position. Otherwise
  choose from that day's sites. An **amber** outline means the value is missing,
  or differs from what is in the photo.
* Click a thumbnail to see the whole photo; click again or press Esc to close.
* The site is written as the title and the description, as Windows does it. The
  subject is also added to the keywords ("Tags"), because a Mac does not show
  Windows' Subject field. Other keywords are kept.
* **Set all rows** changes every row, or only the selected ones (click a
  filename; Shift or Ctrl for more).
* An empty value never erases what is in a photo.
* The picture itself is not re-compressed.

#### Site list

The list is fixed when the app is built. **Import site list…** adds or updates
dates from a CSV with `date,name` (and optionally `lat,lon`) columns; a `tblSite`
export with `Site_Date, Site_Name, Point_Y, Point_X` also works.

This repository is public, so `data/sites.csv` has no positions, and neither does
the installer built by GitHub. **GPS suggestions work only after importing a list
with positions**: give users `data/sites_gps.csv` privately.

To update the lists from the database, then commit `data/sites.csv`:

```bash
python3 build_data.py --sites-from-db
```

Authors come from `../photo-pipeline/mmap-names.toml`; subjects from
`IMAGE_TYPES` in `../mmap-solr/pipeline/generate_site_catalog.py`, without the
obsolete `Misc` and `Artifacts`.

#### Trying it on a Mac

```bash
./run_mac.sh
```

#### Building the Windows installer

GitHub builds it (workflow *MMAP Photo Tagger installer*) on each push that
changes the app or its lists. Download `MMAPPhotoTagger-setup` from the run's
page under *Actions*. Or on a Windows machine with Python 3.11:

```powershell
powershell -ExecutionPolicy Bypass -File build_windows.ps1
```

To let people download it without signing in to GitHub, publish it as a release:
*Actions*, *MMAP Photo Tagger installer*, *Run workflow* on `main`, or

```bash
gh workflow run photo-tagger.yml
```

The public link, which each later publish replaces, is
<https://github.com/jblowe/mmap-code/releases/download/photo-tagger-latest/MMAPPhotoTagger-setup.exe>

The installer is not code-signed, so Windows warns on first run: choose
*More info*, then *Run anyway*.

#### Tests

```bash
python3 -m unittest
```
