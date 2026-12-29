# docs

Pages and documentation about the MMAP project as a whole. Instructions for a
single program stay in that program's own directory. Generated files,
passwords and keys do not belong here.

| File | What it is | Where it is published |
|------|------------|-----------------------|
| [`mmap.html`](mmap.html) | Quick Links: one page listing the MMAP web sites | <https://johnblowe.com/mmap.html>, short link <https://is.gd/mmap1> |

## mmap.html

A single static page: the logo and styles are inside it. The Description column
is commented out, not deleted; to show it, remove the `<!--` and `-->` around
its heading and around the description in each row.

To publish it, from the top of this repository on the Mac:

```bash
scp -i ~/.ssh/jblowe.pem docs/mmap.html ubuntu@54.71.209.160:/var/www/html/mmap.html
ssh -i ~/.ssh/jblowe.pem ubuntu@54.71.209.160 'chmod 644 /var/www/html/mmap.html'
```

Without the `chmod`, the site may answer "Forbidden".

The short link cannot be changed: is.gd links are permanent. If the page moves,
leave a redirect at `https://johnblowe.com/mmap.html`.
