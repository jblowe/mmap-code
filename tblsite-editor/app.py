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
import export_stories
import fields

HERE = Path(__file__).resolve().parent
IDLE_LIMIT = 8 * 3600
TRIES, TRY_WINDOW = 10, 15 * 60      # failed sign-ins allowed per user and server
LAOS_TIME = timezone(timedelta(hours=7))
DEFAULT_SERVERS = [{"name": "This computer (mmap)", "host": "localhost", "port": 5432,
                    "dbname": "mmap", "sslmode": "prefer"}]
NEW_DEFAULTS = {"country": "Lao PDR"}
# installed by root on the server (see DEPLOY.md); without it there is no export button
BOX_SCRIPT = "/usr/local/bin/tblsite-box-put"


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
        INFO_TTL=300,           # seconds before looking again at what the database has
    )
    app.jinja_env.globals["app_version"] = (HERE / "VERSION").read_text(encoding="utf-8").strip()
    servers = servers or load_servers()
    form = json.loads((HERE / "form.json").read_text(encoding="utf-8"))
    all_fields = list(fields.walk(form["tabs"]))
    # passwords stay in this process's memory: run it as a single process
    logins = {}
    failures = {}
    export = export_stories.Export()
    app.extensions["story_export"] = export
    app.config["BOX_COMMAND"] = (["sudo", "-n", "-H", "-u", "ubuntu", BOX_SCRIPT]
                                 if os.path.exists(BOX_SCRIPT) else None)

    def can_export():
        return bool(app.config["BOX_COMMAND"] and g.info["stories"] and g.info["villages"] and g.info["people"])

    def forget(login_id):
        entry = logins.pop(login_id, None)
        if entry:
            entry["link"].close()

    def creds():
        entry = logins.get(session.get("login"))
        if not entry or time.time() - entry["seen"] > IDLE_LIMIT:
            forget(session.get("login"))
            return None
        entry["seen"] = time.time()
        return entry

    def current_link():
        return logins[session["login"]]["link"]

    def expired():
        """The sign-in ended (app restarted, or idle too long), so a page cannot be
        used as it is. Send the user round to it again; app.js keeps what they typed."""
        path = request.path
        for action in ("/accept", "/delete"):      # these are not pages to return to
            if request.method == "POST" and path.endswith(action):
                path = path[:-len(action)]
        if path in ("/login", "/logout"):
            return redirect(url_for("login"), 303)
        session["next"] = path
        if request.method == "POST":
            session["restore"] = path
            flash("Nothing was saved: this page had expired. What you typed will be put back.", "error")
        return redirect(path if creds() else url_for("login"), 303)

    def signed_in(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            entry = creds()
            if not entry:
                return expired()
            link = entry["link"]
            g.server, g.user = entry["server"], link.creds["user"]
            try:
                g.info = link.info(app.config["INFO_TTL"])
                return view(link, *args, **kwargs)
            except psycopg2.Error as e:
                link.known = None                   # look again: something may have changed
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
                return expired()

    @app.context_processor
    def common():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        restore = (request.method == "GET" and bool(g.get("user"))
                   and session.get("restore") == request.path)
        if restore:
            session.pop("restore")
        return {"restore": restore, "csrf": session["csrf"], "info": g.get("info"), "server": g.get("server"),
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
            link = db.Link(chosen)
            try:
                link.info(0)
            except psycopg2.Error as e:
                link.close()
                failures[who] = recent + [time.time()]
                app.logger.warning("sign-in failed for %r on %s: %s", who[1], server["name"], e)
                # on a public site, database messages go to the log only
                detail = "" if app.config["SESSION_COOKIE_SECURE"] else f": {str(e).strip()}"
                flash(f"Sign-in failed{detail or '. Check the user name and password.'}", "error")
            else:
                failures.pop(who, None)
                after, restore = session.get("next"), session.get("restore")
                session.clear()
                if restore:
                    session["restore"] = restore
                session["login"] = secrets.token_hex(32)
                logins[session["login"]] = {"link": link, "server": server["name"], "seen": time.time()}
                return redirect(after or url_for("sites"))     # always a path of our own
        return render_template("login.html", servers=servers)

    @app.post("/logout")
    def logout():
        forget(session.get("login"))
        session.clear()
        return redirect(url_for("login"))

    @app.get("/")
    @signed_in
    def sites(creds):
        filters = {k: request.args.get(k, "").strip() for k in ("q", "district", "status")}
        with db.read(creds) as cur:
            rows = db.list_sites(cur, g.info, **filters)
            districts = db.distinct(cur, g.info, "district")
            stories = db.story_links(cur, g.info)
            alone = []
            if not filters["district"] and not filters["status"]:
                alone = db.stories_without_sites(cur, g.info, filters["q"])
        return render_template("sites.html", rows=rows, filters=filters, date_key=fields.date_key,
                               districts=districts, stories=stories, alone=alone)

    def present():
        return [f for f in all_fields if f["column"] in g.info["columns"]
                and (f["kind"] != "village" or g.info["villages"])]

    def village_list():
        if "village_list" not in g:
            g.village_list = []
            if g.info["villages"]:
                with db.read(current_link()) as cur:
                    g.village_list = db.villages(cur)
        return g.village_list

    def show(record, values, originals, version, **extra):
        """The edit page. values are shown; originals are what a save compares with."""
        on_form = {f["column"] for f in all_fields}
        others = [(k, v) for k, v in (record or {}).items() if k not in on_form
                  and not (k == "Vill_Name" and g.info["villages"])]
        # what a tablet wrote, when it matched no village
        unplaced = record.get("Vill_Name") if record and not record.get("Village_ID") else None
        missing = sorted(on_form - set(g.info["columns"]))
        previous, following = g.get("around", (None, None))     # set by fetch()
        return render_template("site.html", form=form, record=record, values=values,
                               originals=originals, version=version, others=others,
                               missing=missing, parse_multi=fields.parse_multi,
                               previous=previous, following=following, locked=locked(),
                               villages=village_list(), unplaced=unplaced, **extra)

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
        with db.read(creds) as cur:
            record, version, g.around = db.get_with_neighbours(cur, g.info, record_no)
        if record is None:
            abort(404)
        return record, version

    def why(creds, error, values, record_no=None):
        """A database refusal, in words, for a repeated name or short ID."""
        index = error.diag.constraint_name
        if index in db.SPACES:
            column, what = db.SPACES[index]
            return (f"Nothing was saved. The {what} \u201c{values.get(column)}\u201d has a space at the start "
                    f"or end, two spaces together, or a tab. Correct it and save again.")
        if index not in db.UNIQUE:
            return str(error).strip()
        column, what, _ = db.UNIQUE[index]
        with db.read(creds) as cur:
            other = db.holder(cur, index, values.get(column), record_no)
        whose = f"Record {other['Record_No']} \u201c{other['Site_Name']}\u201d" if other else "Another site"
        return (f"Nothing was saved. {whose} already has this {what}: \u201c{values.get(column)}\u201d. "
                f"Differences only in capitals, spaces or punctuation do not count. Choose a different one.")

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
                errors.append(why(creds, e, new))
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
                errors.append(why(creds, e, changes, record_no))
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
        with db.read(creds) as cur:
            entries = db.history(cur, g.info, record_no)
        labels = {f["column"]: f["label"] for f in all_fields}
        named = {v["id"]: v["label"] for v in village_list()}
        for entry in entries:
            entry["changes"] = [(k, named.get(a, a), named.get(b, b)) if k == "Village_ID" else (k, a, b)
                                for k, a, b in entry["changes"]]
        return render_template("history.html", record=record, entries=entries, labels=labels)

    @app.get("/stories/export")
    @signed_in
    def export_status(creds):
        return export.status()

    @app.post("/stories/export")
    @signed_in
    def export_start(creds):
        if not can_export():
            abort(404)
        export.start(creds.creds, app.config["BOX_COMMAND"], app.logger)
        return export.status(), 202

    @app.route("/story/<int:story_id>", methods=["GET", "POST"])
    @signed_in
    def story(creds, story_id):
        if not g.info["stories"]:
            abort(404)

        def read():
            with db.read(creds) as cur:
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

        def story_parts():
            """With villages picked by ID, the story's copies of the name are not edited."""
            return [p for p in db.STORY_PARTS if not (p[0] == "Village_Name" and g.info["villages"])]

        def village_of(village_id):
            return next((v for v in village_list() if str(v["id"]) == str(village_id)), {})

        def current_values(record, people):
            """Every editable field on the page, as text: {form name: value}."""
            columns = ["Translation_Note", "Editor_Notes", "Interview_Date", "Reviewed"]
            columns += [f"{name}_{lang}" for name, _ in story_parts() for lang in ("Lo", "En")]
            if g.info["villages"]:
                columns.append("Village_ID")
            out = {c: text(record[c]) for c in columns if c in record}
            if g.info["village_lo"]:
                village = village_of(record.get("Village_ID"))
                out["Village_Lo"] = text(village.get("lo"))
            for person in people:
                columns = [f"{name}_{lang}" for name, _ in db.PERSON_PARTS for lang in ("Lo", "En")]
                for c in columns + ["Age"]:
                    # the page says "Called", not "Name", to keep password managers away
                    out[f"p{person['Participant_ID']}-{c.replace('Name_', 'Called_')}"] = text(person[c])
            return out

        def to_db(column, value):
            if column == "Reviewed":
                return value == "1"
            if not value.strip() and column != "Village_ID":
                return None
            if column == "Village_ID":
                if not village_of(value):
                    raise ValueError("Choose a village for this story.")
                return int(value)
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
            parts = [(name, label) for name, label in story_parts() if name + "_Lo" in record]
            groups, known = [], {}
            if g.info["manage_people"]:
                with db.read(creds) as cur:
                    known = db.known_people(cur, story_id)
            for role in db.ROLES:
                members = []
                # someone with both roles is listed once, under the first
                for person in (p for p in people if p["roles"][0] == role):
                    pid = person["Participant_ID"]
                    members.append({"id": pid, "roles": person["roles"],
                                    "title": f"{' and '.join(person['roles']).capitalize()} {len(members) + 1}",
                                    "version": (versions or {}).get(pid, person["_version"])})
                groups.append({"role": role, "members": members, "known": known.get(role, [])})
            return render_template("story.html", record=record, parts=parts, groups=groups,
                                   person_parts=db.PERSON_PARTS, values=values,
                                   originals=originals, version=version, villages=village_list(),
                                   can_export=can_export(),
                                   village=village_of(record.get("Village_ID")), **extra)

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

        # "add:<role>" or "remove:<role>:<id>": the buttons save the page as well
        action, _, rest = request.form.get("do", "").partition(":")
        role, _, target = rest.partition(":")
        if action and (action not in ("add", "remove") or role not in db.ROLES
                       or not g.info["manage_people"]):
            abort(400)
        picked = request.form.get(f"who-{role}", type=int) if action == "add" else None
        if action == "remove" and not target.isdigit():
            abort(400)
        # people on the submitted page who are no longer in the story
        gone = {int(k[3:]) for k in request.form if k.startswith("pv-")} - set(versions)

        story_changes, person_changes, errors = {}, {}, []
        for name, value in mine.items():
            who, dash, column = name.rpartition("-")
            try:
                if dash:
                    column = column.replace("Called_", "Name_")
                    person_changes.setdefault(int(who[1:]), {})[column] = to_db(column, value)
                else:
                    story_changes[column] = to_db(column, value)
            except ValueError as e:
                errors.append(str(e))
        village_lo = None                       # (village ID, new Lao name)
        if not errors and g.info["villages"]:
            moved = "Village_ID" in story_changes
            chosen = village_of(story_changes.get("Village_ID", record["Village_ID"]))
            typed = story_changes.pop("Village_Lo", None)
            if "Village_Lo" in mine and not moved and chosen:
                village_lo = (chosen["id"], typed)
                if "Village_Name_Lo" in record:
                    story_changes["Village_Name_Lo"] = typed
            if moved:                           # the story's copies follow the village
                for column, name in (("Village_Name_En", chosen["name"]), ("Village_Name_Lo", chosen["lo"])):
                    if column in record:
                        story_changes[column] = name
                # the box was filled from the village list: anything else in it was typed, so keep it
                if "Village_Lo" in mine and chosen and (typed or "") != (chosen["lo"] or ""):
                    village_lo = (chosen["id"], typed)
                    if "Village_Name_Lo" in record:
                        story_changes["Village_Name_Lo"] = typed
        if not errors:
            try:
                with db.transaction(creds) as cur:
                    if gone:
                        raise db.Conflict()
                    db.update_story(cur, story_id, version, story_changes)
                    if village_lo:
                        db.set_village_lo(cur, *village_lo)
                    for pid, changes in person_changes.items():
                        db.update_person(cur, pid, versions[pid], changes)
                    done, anchor = "", None
                    if action == "add":
                        if picked and picked not in {p["id"] for p in db.known_people(cur, story_id)[role]}:
                            raise db.Conflict()
                        anchor = f"p{db.add_person(cur, story_id, role, picked)}"
                        done = f"Added an {role}."
                    elif action == "remove":
                        deleted = db.remove_person(cur, story_id, role, int(target))
                        done = f"Removed the {role}." + (" They are in no other story, so their "
                                                         "details were deleted." if deleted else "")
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
                said = [f"Saved {len(mine)} field(s)."] if mine else []
                said += [done] if done else []
                flash(" ".join(said) or "Nothing had changed.", "ok")
                return redirect(url_for("story", story_id=story_id, _anchor=anchor))
        for message in errors:
            flash(message, "error")
        return show(record, people, values, originals, version, versions, dirty=True)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 3020)))
