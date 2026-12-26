#!/usr/bin/env python3
"""How long do the pages take on this server? Reads only.

    PYTHONDONTWRITEBYTECODE=1 ~/venv/bin/python timing.py DATABASE_USER

Times the app itself, without the web server or the network to the browser.
Uses the first DigitalOcean server in instance/servers.json, else the first one.
"""
import getpass
import re
import sys
import time

import app as editor
import db

if len(sys.argv) != 2:
    sys.exit(__doc__)
user = sys.argv[1]
password = getpass.getpass(f"Database password for {user}: ")
servers = editor.load_servers()
index = next((n for n, s in enumerate(servers) if "ondigitalocean" in s["host"]), 0)
client = editor.app.test_client()
client.environ_base["wsgi.url_scheme"] = "https"


def timed(label, work):
    start = time.time()
    reply = work()
    print(f"{label:28} {time.time() - start:.2f} s")
    return reply


token = re.search(r'name="csrf" value="(\w+)"', client.get("/login").get_data(as_text=True)).group(1)
reply = timed("sign in (connects)", lambda: client.post(
    "/login", data={"csrf": token, "server": str(index), "user": user, "password": password}))
if reply.status_code != 302:
    sys.exit("sign-in failed")

creds = {k: servers[index][k] for k in ("host", "port", "dbname", "sslmode") if k in servers[index]}
with db.read(dict(creds, user=user, password=password)) as cur:
    cur.execute('SELECT "Story_ID" AS story, "Site_Record_No" AS site FROM "tblStorySites" ORDER BY 1 LIMIT 1')
    pick = cur.fetchone()

for url in ("/", f"/site/{pick['site']}", f"/story/{pick['story']}"):
    for _ in range(3):
        status = timed(url, lambda: client.get(url)).status_code
        if status != 200:
            print(f"  ...but it returned {status}")
