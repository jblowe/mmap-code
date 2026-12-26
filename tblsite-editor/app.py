"""tblsite-editor: edit tblSite in a browser, laid out like the QField SiteForm."""
from __future__ import annotations

import json
import os
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

import psycopg2
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

import db
import fields

HERE = Path(__file__).resolve().parent
IDLE_LIMIT = 8 * 3600
TRIES, TRY_WINDOW = 10, 15 * 60      # failed sign-ins allowed per user and server
LAOS_TIME = timezone(timedelta(hours=7))
DEFAULT_SERVERS = [{"name": "This computer (mmap)", "host": "localhost", "port": 5432,
                    "dbname": "mmap", "sslmode": "prefer"}]
NEW_DEFAULTS = {"country": "Lao PDR"}


def load_servers():
    path = Path(os.environ.get("TBLSITE_SERVERS", HERE / "instance" / "servers.json"))
    return json.loads(path.read_text()) if path.exists() else DEFAULT_SERVERS


def create_app(servers=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=secrets.token_hex(32),
        SESSION_COOKIE_NAME="tblsite_editor",
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("TBLSITE_HTTPS") == "1",
        MAX_CONTENT_LENGTH=1024 * 1024,
    )
    servers = servers or load_servers()
    form = json.loads((HERE / "form.json").read_text(encoding="utf-8"))
    all_fields = list(fields.walk(form["tabs"]))
    # passwords stay in this process's memory: run it as a single process
    logins = {}
    failures = {}

    def creds():
        entry = logins.get(session.get("login"))
        if not entry or time.time() - entry["seen"] > IDLE_LIMIT:
            logins.pop(session.get("login"), None)
            return None
        entry["seen"] = time.time()
        return entry

    def entry_creds():
        return logins[session["login"]]["creds"]

    def signed_in(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            entry = creds()
            if not entry:
                return redirect(url_for("login"))
            g.server, g.user = entry["server"], entry["creds"]["user"]
            try:
                with db.transaction(entry["creds"]) as cur:
                    g.info = db.describe(cur)
                return view(entry["creds"], *args, **kwargs)
            except psycopg2.Error as e:
                return render_template("error.html", message=str(e).strip()), 500
        return wrapper

    def today():
        return datetime.now(LAOS_TIME).date().isoformat()

    @app.url_defaults
    def version_static(endpoint, values):
        """A new address whenever a file changes, so browsers drop their old copy."""
        if endpoint == "static":
            path = HERE / "static" / values.get("filename", "")
            if path.is_file():
                values["v"] = int(path.stat().st_mtime)

    @app.before_request
    def check_csrf():
        if request.method == "POST":
            sent = request.form.get("csrf", "")
            if not secrets.compare_digest(sent.encode(), session.get("csrf", "").encode()) or not sent:
                abort(400, "This page has expired. Go back, reload and try again.")

    @app.context_processor
    def common():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        return {"csrf": session["csrf"], "info": g.get("info"), "server": g.get("server"),
                "user": g.get("user"), "number_text": fields.number_text,
                "iso_date": fields.iso_date, "today": today}

    @app.after_request
    def headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            index = request.form.get("server", type=int)
            if index is None or not 0 <= index < len(servers):
                abort(400)
            server = servers[index]
            chosen = {k: server[k] for k in ("host", "port", "dbname", "sslmode") if k in server}
            chosen.update(user=request.form.get("user", "").strip(),
                          password=request.form.get("password", ""))
            who = (index, chosen["user"])
            recent = [t for t in failures.get(who, []) if time.time() - t < TRY_WINDOW]
            if len(recent) >= TRIES:
                flash("Too many failed sign-ins. Wait 15 minutes and try again.", "error")
                return render_template("login.html", servers=servers), 429
            try:
                with db.transaction(chosen) as cur:
                    db.describe(cur)
            except psycopg2.Error as e:
                failures[who] = recent + [time.time()]
                app.logger.warning("sign-in failed for %r on %s: %s", who[1], server["name"], e)
                # on a public site, database messages go to the log only
                detail = "" if app.config["SESSION_COOKIE_SECURE"] else f": {str(e).strip()}"
                flash(f"Sign-in failed{detail or '. Check the user name and password.'}", "error")
            else:
                failures.pop(who, None)
                session.clear()
                session["login"] = secrets.token_hex(32)
                logins[session["login"]] = {"creds": chosen, "server": server["name"], "seen": time.time()}
                return redirect(url_for("sites"))
        return render_template("login.html", servers=servers)

    @app.post("/logout")
    def logout():
        logins.pop(session.get("login"), None)
        session.clear()
        return redirect(url_for("login"))

    @app.get("/")
    @signed_in
    def sites(creds):
        filters = {k: request.args.get(k, "").strip() for k in ("q", "district", "status")}
        with db.transaction(creds) as cur:
            rows = db.list_sites(cur, g.info, **filters)
            districts = db.distinct(cur, g.info, "district")
            stories = db.story_links(cur, g.info)
        return render_template("sites.html", rows=rows, filters=filters, date_key=fields.date_key,
                               districts=districts, stories=stories)

    def present():
        return [f for f in all_fields if f["column"] in g.info["columns"]]

    def show(record, values, originals, version, **extra):
        """The edit page. values are shown; originals are what a save compares with."""
        on_form = {f["column"] for f in all_fields}
        others = [(k, v) for k, v in (record or {}).items() if k not in on_form]
        missing = sorted(on_form - set(g.info["columns"]))
        previous = following = None
        if record:
            with db.transaction(entry_creds()) as cur:
                previous, following = db.neighbours(cur, g.info, record["Record_No"])
        return render_template("site.html", form=form, record=record, values=values,
                               originals=originals, version=version, others=others,
                               missing=missing, parse_multi=fields.parse_multi,
                               previous=previous, following=following, locked=locked(), **extra)

    def locked():
        """Columns the user cannot change."""
        return {f["column"] for f in present()
                if fields.read_only(f, g.info["columns"][f["column"]])}

    def stored(record):
        return {f["column"]: fields.to_form(f, record.get(f["column"])) for f in present()}

    def posted():
        """(originals, values, changed columns) from a submitted form."""
        originals, values, changed = {}, {}, []
        fixed = locked()
        for f in present():
            if f["column"] in fixed:
                continue
            name = f["column"]
            originals[name], values[name] = fields.submitted(f, request.form)
            if values[name] != originals[name]:
                changed.append(f)
        return originals, values, changed

    def convert(chosen, values):
        out, errors = {}, []
        for f in chosen:
            try:
                out[f["column"]] = fields.to_db(f, values[f["column"]], g.info["columns"][f["column"]])
            except ValueError as e:
                errors.append(str(e))
        return out, errors

    def fetch(creds, record_no):
        with db.transaction(creds) as cur:
            record, version = db.get(cur, record_no)
        if record is None:
            abort(404)
        return record, version

    @app.route("/site/new", methods=["GET", "POST"])
    @signed_in
    def new_site(creds):
        if request.method == "GET":
            defaults = dict(NEW_DEFAULTS, Site_Date=today())
            values = {f["column"]: defaults.get(f["column"], fields.to_form(f, None)) for f in present()}
            return show(None, values, values, "")
        _, values, _ = posted()
        filled = [f for f in present() if f["column"] in values
                  and (f["kind"] == "checkbox" or values[f["column"]].strip())]
        new, errors = convert(filled, values)
        if "Site_Date" in g.info["columns"]:
            new["Site_Date"] = today()
        if not str(new.get("Site_Name") or "").strip():
            errors.append("Site name is required.")
        if not errors:
            try:
                with db.transaction(creds) as cur:
                    record_no = db.insert(cur, g.info, new)
            except psycopg2.Error as e:
                errors.append(str(e).strip())
            else:
                flash(f"Added record {record_no}.", "ok")
                return redirect(url_for("site", record_no=record_no))
        for message in errors:
            flash(message, "error")
        return show(None, values, values, "")

    @app.route("/site/<int:record_no>", methods=["GET", "POST"])
    @signed_in
    def site(creds, record_no):
        if request.method == "GET":
            record, version = fetch(creds, record_no)
            values = stored(record)
            return show(record, values, values, version)

        originals, values, changed = posted()
        changes, errors = convert(changed, values)
        if "Site_Name" in changes and not str(changes["Site_Name"] or "").strip():
            errors.append("Site name is required.")
        version = request.form.get("version", "")
        if not errors:
            try:
                with db.transaction(creds) as cur:
                    db.update(cur, g.info, record_no, version, changes)
            except db.Conflict:
                record, current = fetch(creds, record_no)
                now = stored(record)
                mine = {f["column"]: values[f["column"]] for f in changed}
                others = [(f["label"], originals[f["column"]], now[f["column"]])
                          for f in present()
                          if f["column"] in originals and now[f["column"]] != originals[f["column"]]]
                flash("Not saved: this record was changed after you opened it.", "error")
                return show(record, dict(now, **mine), now, current, conflict=others)
            except psycopg2.Error as e:
                errors.append(str(e).strip())
            else:
                flash(f"Saved {len(changes)} field(s)." if changes else "Nothing had changed.", "ok")
                return redirect(url_for("site", record_no=record_no))
        record, _ = fetch(creds, record_no)
        for message in errors:
            flash(message, "error")
        return show(record, values, originals, version)

    @app.route("/site/<int:record_no>/delete", methods=["GET", "POST"])
    @signed_in
    def delete_site(creds, record_no):
        record, version = fetch(creds, record_no)
        if request.method == "GET":
            return render_template("delete.html", record=record, version=version)
        try:
            with db.transaction(creds) as cur:
                db.delete(cur, record_no, request.form.get("version", ""))
        except db.Conflict:
            flash("Not deleted: this record was changed after you opened it.", "error")
            return redirect(url_for("site", record_no=record_no))
        except psycopg2.Error as e:
            flash(str(e).strip(), "error")
            return redirect(url_for("site", record_no=record_no))
        kept = " A copy is in tblSite_history." if g.info["keeps_deleted"] else ""
        flash(f"Deleted record {record_no}.{kept}", "ok")
        return redirect(url_for("sites"))

    @app.post("/site/<int:record_no>/accept")
    @signed_in
    def accept_site(creds, record_no):
        if "Load_Status" not in g.info["columns"]:
            abort(403)
        try:
            with db.transaction(creds) as cur:
                done = db.accept(cur, record_no)
        except psycopg2.Error as e:
            flash(str(e).strip(), "error")
        else:
            flash("Accepted." if done else "This record was not waiting to be accepted.",
                  "ok" if done else "error")
        return redirect(url_for("site", record_no=record_no))

    @app.get("/site/<int:record_no>/history")
    @signed_in
    def site_history(creds, record_no):
        if not g.info["history"]:
            abort(404)
        record, _ = fetch(creds, record_no)
        with db.transaction(creds) as cur:
            entries = db.history(cur, g.info, record_no)
        labels = {f["column"]: f["label"] for f in all_fields}
        return render_template("history.html", record=record, entries=entries, labels=labels)

    @app.route("/story/<int:story_id>", methods=["GET", "POST"])
    @signed_in
    def story(creds, story_id):
        if not g.info["stories"]:
            abort(404)

        def read():
            with db.transaction(creds) as cur:
                record, version = db.get_story(cur, story_id)
                people = db.get_people(cur, story_id) if record and g.info["people"] else []
            if record is None:
                abort(404)
            return record, version, people

        def text(value):
            if isinstance(value, bool):         # the Reviewed tick
                return "1" if value else "0"
            if value is None:
                return ""
            return str(value).replace("\r\n", "\n")

        def current_values(record, people):
            """Every editable field on the page, as text: {form name: value}."""
            columns = ["Translation_Note", "Editor_Notes", "Interview_Date", "Reviewed"]
            columns += [f"{name}_{lang}" for name, _ in db.STORY_PARTS for lang in ("Lo", "En")]
            out = {c: text(record[c]) for c in columns if c in record}
            for person in people:
                columns = [f"{name}_{lang}" for name, _ in db.PERSON_PARTS for lang in ("Lo", "En")]
                for c in columns + ["Age"]:
                    out[f"p{person['Participant_ID']}-{c}"] = text(person[c])
            return out

        def to_db(column, value):
            if column == "Reviewed":
                return value == "1"
            if not value.strip():
                return None
            try:
                if column == "Interview_Date":
                    return date.fromisoformat(value.strip()).isoformat()
                if column == "Age":
                    return int(value)
            except ValueError:
                wanted = "a date (YYYY-MM-DD)" if column == "Interview_Date" else "a whole number"
                raise ValueError(f"{column.replace('_', ' ')}: \"{value}\" is not {wanted}.")
            return value

        def show(record, people, values, originals, version, versions=None, **extra):
            parts = [(name, label) for name, label in db.STORY_PARTS if name + "_Lo" in record]
            numbered, seen = [], {}
            for person in people:
                role = " and ".join(person["roles"]).capitalize()
                seen[role] = seen.get(role, 0) + 1
                pid = person["Participant_ID"]
                numbered.append({"id": pid, "title": f"{role} {seen[role]}",
                                 "version": (versions or {}).get(pid, person["_version"])})
            return render_template("story.html", record=record, parts=parts, people=numbered,
                                   person_parts=db.PERSON_PARTS, values=values,
                                   originals=originals, version=version, **extra)

        record, version, people = read()
        now = current_values(record, people)
        if request.method == "GET":
            return show(record, people, now, now, version)

        originals = {c: text(request.form.get("orig-" + c, now[c])) for c in now}
        values = {c: text(request.form.get(c, originals[c])) for c in now}
        if "Reviewed" in now:                   # an unticked box is not sent at all
            values["Reviewed"] = "1" if request.form.get("Reviewed") else "0"
        mine = {c: values[c] for c in now if values[c] != originals[c]}
        version = request.form.get("version", "")
        versions = {p["Participant_ID"]: request.form.get(f"pv-{p['Participant_ID']}", "") for p in people}

        story_changes, person_changes, errors = {}, {}, []
        for name, value in mine.items():
            who, dash, column = name.rpartition("-")
            try:
                if dash:
                    person_changes.setdefault(int(who[1:]), {})[column] = to_db(column, value)
                else:
                    story_changes[column] = to_db(column, value)
            except ValueError as e:
                errors.append(str(e))
        if not errors:
            try:
                with db.transaction(creds) as cur:
                    db.update_story(cur, story_id, version, story_changes)
                    for pid, changes in person_changes.items():
                        db.update_person(cur, pid, versions[pid], changes)
            except db.Conflict:
                record, current, people = read()
                now = current_values(record, people)
                flash("Not saved: this story, or a person in it, was changed after you opened it. "
                      "Check your text and save again.", "error")
                theirs = [(c, now[c]) for c in now if c in originals and now[c] != originals[c]]
                return show(record, people, dict(now, **mine), now, current, conflict=theirs, dirty=True)
            except psycopg2.Error as e:
                errors.append(str(e).strip())
            else:
                flash(f"Saved {len(mine)} field(s)." if mine else "Nothing had changed.", "ok")
                return redirect(url_for("story", story_id=story_id))
        for message in errors:
            flash(message, "error")
        return show(record, people, values, originals, version, versions, dirty=True)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 3020)))
