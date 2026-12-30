# docs

Pages and documentation about the MMAP project as a whole. Instructions for a
single program stay in that program's own directory. Generated files,
passwords and keys do not belong here.

| File | What it is | Where it is published |
|------|------------|-----------------------|
| [`mmap.html`](mmap.html) | Quick Links: one page listing the MMAP web sites, in Lao and English | <https://johnblowe.com/mmap.html>, short link <https://is.gd/mmap1> |
| [`mmap-poster.docx`](mmap-poster.docx) | A4 wall poster: the Wi-Fi details, the short link and a screenshot of the Quick Links page. The password is left as `<password>`. | On the wall, printed from a PDF |

## mmap.html

A single static page: the logo, flags, styles and script are inside it. The flag
buttons switch between Lao, the default, and English; the page remembers each
visitor's choice. `mmap.html#en` and `mmap.html#lo` link to one language.

Each language has its own table, so make every change to a link in both.

The Description column is commented out, not deleted; to show it, remove the
`<!--` and `-->` around its heading and around the description in each row, in
both tables.

To publish it, from the top of this repository on the Mac:

```bash
scp -i ~/.ssh/jblowe.pem docs/mmap.html ubuntu@54.71.209.160:/var/www/html/mmap.html
ssh -i ~/.ssh/jblowe.pem ubuntu@54.71.209.160 'chmod 644 /var/www/html/mmap.html'
```

Without the `chmod`, the site may answer "Forbidden".

The short link cannot be changed: is.gd links are permanent. If the page moves,
leave a redirect at `https://johnblowe.com/mmap.html`.

## mmap-poster

This repository is public, so the Wi-Fi password must not be committed. The Word
file has `<password>` in its place, and git ignores `mmap-poster.pdf`, the copy
to print, which has the real one.

To make the PDF again: open the Word file, type the password over `<password>`,
export it as `docs/mmap-poster.pdf`, and close the Word file without saving.
Print at actual size (100%) on A4.

The screenshot is a picture, so it needs replacing if `mmap.html` changes.
