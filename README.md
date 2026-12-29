# mmap-code

Code for the **Middle Mekong Archaeology Project (MMAP)** — managing its
metadata, images, and search. This repository collects seven
codebases, each in its own top-level directory, plus project documentation:

| Directory | What it is |
|-----------|------------|
| [`blacklight/`](blacklight/) | Ruby on Rails / [Blacklight](https://projectblacklight.org/) web app: the public search interface over the MMAP Solr index. |
| [`mmap-solr/`](mmap-solr/) | Shell/Python scripts to build and refresh the Solr core from the Postgres database, and to manage images and their derivatives. |
| [`photo-pipeline/`](photo-pipeline/) | Files new field photos into the `originals` tree and fills in their metadata. |
| [`photo-tagger/`](photo-tagger/) | A small Windows 11 desktop app for writing author, site, subject and date into photos. |
| [`site-stories/`](site-stories/) | Imports the village interview documents (Lao and English) into Postgres. |
| [`pg-editor/`](pg-editor/) | A small Flask web app for browsing and editing the MMAP Postgres tables directly in the browser. |
| [`tblsite-editor/`](tblsite-editor/) | A small Flask web app for editing the site records (`tblSite`) and their stories, laid out like the QField form. |
| [`docs/`](docs/) | Documentation and pages for the project as a whole, such as the Quick Links page. |

Each directory has its own README with setup and usage details.

## How the pieces fit together

- The authoritative data lives in a **Postgres** database, edited via **`pg-editor`**.
- **`mmap-solr`** reads Postgres (e.g. `tblSite`) to build/refresh the **Solr** core
  and to generate image derivatives.
- **`blacklight`** is the Rails web app that searches the Solr core.

```bash
# Refresh the Solr core and image derivatives (from tblSite in Postgres)
cd mmap-solr
./update_mmap.sh

# build_derivatives.sh creates a parallel dir of smaller images
./pipeline/build_derivatives.sh --clean --size 640 --quality 70 ORIGINAL_DIR DERIVATIVES_DIR
```
