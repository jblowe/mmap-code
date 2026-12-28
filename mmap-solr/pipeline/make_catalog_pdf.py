#!/usr/bin/env python3
"""
Prints the Site Catalog to PDF with headless Chrome.

    python3 make_catalog_pdf.py site_report.html DERIVATIVES site_report.pdf

The page's print styles decide what appears. Photos are read from DERIVATIVES,
since the public image server asks for a password. Set CHROME to choose the
browser; without one, no PDF is made and nothing fails.
"""

import functools
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

BROWSERS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
# The map library lays the overview map out once, at its size on screen, so that
# size has to be the printed one.
PDF_CSS = """<style>
.all-sites-map { width: 7.4in !important; height: 8.5in !important; min-height: 0 !important; }
.leaflet-control-zoom { display: none; }
</style>
"""
TIMEOUT = 1200          # seconds


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def find_browser():
    for name in filter(None, (os.environ.get("CHROME"), *BROWSERS)):
        found = shutil.which(name) or (name if Path(name).is_file() else None)
        if found:
            return found
    return None


def prepare(page, derivatives):
    """The page with local photos and without what print hides; photos not found."""
    missing = []

    def local(match):
        path = html.unescape(match.group(2))
        if not (derivatives / path).is_file():
            missing.append(path)
            return match.group(0)
        return f'{match.group(1)}photos/{quote(path)}"'

    page = re.sub(r'(<img\b[^>]*?\bsrc=")https?://[^"]*?/mmap-images/([^"]*)"', local, page)
    # the embedded Google maps are hidden in print: do not load one per site
    page = re.sub(r"<iframe\b[^>]*></iframe>", "", page)
    return page.replace("</head>", PDF_CSS + "</head>", 1), missing


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__.strip())
    source, derivatives, out = (Path(a).resolve() for a in sys.argv[1:])
    browser = find_browser()
    if not browser:
        print("    no Chrome or Chromium found: PDF not made")
        return
    page, missing = prepare(source.read_text(encoding="utf-8"), derivatives)

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        site = tmp / "site"
        site.mkdir()
        (site / "index.html").write_text(page, encoding="utf-8")
        (site / "photos").symlink_to(derivatives)
        # served rather than opened as a file: the map tiles are refused without a referrer
        server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(site)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        made = tmp / "catalog.pdf"
        command = [browser, "--headless=new", "--disable-gpu", f"--user-data-dir={tmp / 'profile'}",
                   "--no-pdf-header-footer", "--virtual-time-budget=60000",
                   f"--print-to-pdf={made}", f"http://127.0.0.1:{server.server_port}/index.html"]
        if shutil.which("choom"):   # short of memory, lose the browser and not the search server
            command = ["choom", "-n", "1000", "--", *command]
        try:
            run = subprocess.run(command, capture_output=True, text=True, errors="replace",
                                 timeout=TIMEOUT)
        finally:
            server.shutdown()
        if run.returncode or not made.is_file() or not made.stat().st_size:
            sys.exit(f"ERROR: no PDF (exit {run.returncode}): {run.stderr.strip()[-800:]}")
        shutil.move(made, out)
    out.chmod(0o644)
    print(f"    {out.name}: {out.stat().st_size / 1e6:.0f} MB")
    if missing:
        print(f"    {len(missing)} photos not found in {derivatives}, e.g. {missing[0]}")


if __name__ == "__main__":
    main()
