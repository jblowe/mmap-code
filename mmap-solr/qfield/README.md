# QField site form

The project (form, `data.gpkg`, photos and map tiles) is kept outside git.
Each version is a folder named for it, holding `<name>.qgs`,
`<name>_attachments.zip`, `data.gpkg`, `DCIM/`, `layouts/` and the map tiles.

Target device: Samsung Galaxy Tab Active5 5G (SM-X308U), portrait.

## Install on a tablet

1. Zip the version folder:
   `zip -r mmap-v2.2.0.zip mmap-v2.2.0 -x '*.DS_Store'`
2. Copy the zip to the tablet and import it in QField (Open local file,
   Import project from ZIP).
3. Open the `.qgs`, turn on digitizing or open the attribute table, and tap the
   pencil to edit.

Collect data from a tablet before replacing its project with a new version.

## Getting data into the database

Export the site layer as CSV, then use `pipeline/load_tablet_gis.sh` (see
`pipeline/README.md`). Ticked boxes load as -1. The loader skips any site
whose name is already in `tblSite`.

## Versions

### mmap-v2.2.0 (22 December 2026)

- Accessibility: added "Boat".
- Visit 2: country, province and district on their own lines.
- Site type/activity: added "Metal working site".
- Other conditions: added "Cave height above terrace (m)", "Trench", "Moat".
- Disturbances: added "Fire", "Bomb crater".
- Site functions: added "Animist practice", "Wartime occupation".

### mmap-v2.1.0

Reorganised tabs for portrait, separate Lithics and Ceramics tabs, new fields,
and Accessibility as a multiple choice.
