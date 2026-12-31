### photo-tagger

A small desktop app for Windows 11 (it also runs on a Mac) that writes Author,
Title (site), Subject, Date, Comments and Rating into photos.

#### Using it

Drop photos or folders on the window (or on the desktop shortcut), or use
**Choose folder…** (everything in it, subfolders too) or **Choose photos…**
(Ctrl- or Shift-click for several). A large folder
shows a progress bar; **Stop** keeps what has loaded so far. Check the table, then
press **Save**.

The outline around a field shows what Save will do with it:

| Outline | Save |
|---|---|
| none | leaves it as it is |
| amber | writes the app's value |
| green | writes the value you set |
| red | check it: the photo names another author (replaced if a name is chosen; turns green once you pick one), has a subject that is not on the list (kept unless you choose another), or the date is not usable |

Picking the value an amber field already shows turns it green. Before saving, a
message counts the photos whose author will be written: a different name, the
same name written in full, or a new one. After **Save** the
amber and green outlines go away.

Expect amber on newly opened photos: **Save** changes them even if you edit
nothing (full author names, suggested sites, spellings, keywords, a missing date
taken from the filename). The small text under a field says why:

| Text | Meaning |
|---|---|
| in photo: … | what is there now; **Save** replaces it |
| not in photo | **Save** adds it |
| adds it to keywords | the Subject is there already but not among the keywords ("Tags"); **Save** copies it there. Macs show keywords, not Windows' Subject |
| completes other tags | the value is there in one place but not in the others that hold it |
| only site that day, GPS, … m away, from the description | why this site is suggested |
| not a listed site for this date | check the spelling against the site list |
| not on the list, remains as is | the Subject in the photo matches nothing in the list, even allowing for case and spelling. **Save** keeps it, and copies it to the keywords |
| empty: old one is kept | the comment box is empty; the photo keeps its comment |

* **Author** shows the short name; the full name in Latin, Lao and Thai is
  written into the photo. A **red** outline means the photo already names
  someone else, or spells the name differently. The app also matches on a similar
  first name, so check these.
* **Title** is filled from the photo if it has one; else when there was only one
  site that day, or one within 300 m of the photo's GPS position. Otherwise
  choose from that day's sites.
* A long filename is shortened in the middle; hover over it to see all of it.
* Click a thumbnail to see the whole photo; click again or press Esc to close.
* The site is written as the title. **Descriptions are never written or changed**,
  so one can still name an old site after the title is corrected. The
  subject is also added to the keywords ("Tags"), because a Mac does not show
  Windows' Subject field. Other keywords are kept.
* **Set all rows** (Author and Subject) changes every row, or only the selected ones (click a
  filename; Shift or Ctrl for more).
* **Comments** is free text, two lines visible, written as Windows' "Comments"
  (and EXIF UserComment). It shows what is in the photo, which on some phones is
  machine-made text, and is written only if you change it.
* **Rating**, one to five stars, is for ordering photos for display. Click a
  star; click the same star again to remove the rating. It is written as the XMP
  and Windows rating, only if you change it.
* An empty value never erases what is in a photo (except a rating you remove).
* The **bin** button at the end of a row deletes that photo's file from the disk,
  after asking. **It cannot be undone.** (**Remove selected** and **Clear** only
  take photos off the list.)
* **Save** rewrites the photos where they are and keeps no copy (Box keeps
  earlier versions). The picture itself is not re-compressed.

#### Site list

The list is fixed when the app is built. **Import site list…** adds or updates
dates from a CSV with `date,name` (and optionally `lat,lon`) columns; a `tblSite`
export with `Site_Date, Site_Name, Point_Y, Point_X` also works.

This repository is public, so `data/sites.csv` has no positions, and neither does
the installer built by GitHub. **GPS suggestions work only after importing a list
with positions**: give users `data/sites_gps.csv` privately.

To update the lists from `tblSite`, then commit `data/sites.csv`. The database is
the one in `CONNECT_STRING`, else in `../mmap-solr/update_mmap.local`; it is only
read.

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
page under *Actions*. Such a build is version `dev`, and nothing is published.
Or on a Windows machine with Python 3.11:

```powershell
powershell -ExecutionPolicy Bypass -File build_windows.ps1
```

The installer is not code-signed, so Windows warns on first run: choose
*More info*, then *Run anyway*.

#### Releases

Either ask Claude ("release a minor version of the photo tagger"), or follow
this recipe. Commit and push, then on the Mac, in this folder, choose what kind
of release it is:

```bash
./release.sh patch    # fixes                        1.3.0 -> 1.3.1
./release.sh minor    # new features                 1.3.0 -> 1.4.0
./release.sh major    # big changes in how it works  1.3.0 -> 2.0.0
```

It shows the changes and the new number, and after you answer `y`, GitHub builds,
tests and publishes. The installer, `MMAPPhotoTagger-X.Y.Z-setup.exe`, is then
checked and copied to `~/Downloads` and to `MMAP-Laos/Tools` in Box; older ones
stay. The app shows its version in the window title. It needs the GitHub
command line, `gh`, signed in.

A release can also be started from GitHub (*Actions*, *MMAP Photo Tagger
installer*, *Run workflow* on `main`). GitHub cannot reach your computer, so
afterwards run `./release.sh fetch`.

How it works: `release.sh` and the workflow `.github/workflows/photo-tagger.yml`,
nothing else (not Commitizen). The version is the highest `photo-tagger-vX.Y.Z`
git tag plus the step you choose; it is not guessed from commit messages, and no
version number is kept in a file.

Each version has its own page under *Releases*. The link for the team, always
the newest version, needs no sign-in:
<https://github.com/jblowe/mmap-code/releases/download/photo-tagger-latest/MMAPPhotoTagger-setup.exe>

#### Tests

```bash
python3 -m unittest
```
