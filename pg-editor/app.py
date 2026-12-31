"""pg-editor: view and edit the tables of a Postgres database in a browser."""
from __future__ import annotations

import json
import os
import secrets
import threading
import time
from functools import wraps
from pathlib import Path
from typing import Any, Dict, List, Tuple

from flask import (
    Flask, Request, abort, flash, g, redirect, render_template, request, session, url_for
)
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

import config as cfg
from crosswalk import ColumnMeta, load_crosswalk, save_crosswalk
from introspect import load_schema
from db import get_engine, identify, make_db_url
from forms import (
    changed_values, display_value, input_type_for_pg, is_long_text
)

PK_NAME = "Record_No"
HERE = Path(__file__).resolve().parent
IDLE_LIMIT = 8 * 3600               # a sign-in unused this long ends
TRIES, TRY_WINDOW = 10, 15 * 60     # failed sign-ins allowed per user and server
MAX_PICK = 2000                     # longest record list offered as a drop-down
PER_PAGE_OPTIONS = [10, 25, 50, 100]
FORM_LIMIT = 8 * 1024 * 1024        # a wide table's grid is a big form
DEFAULT_SERVERS = [{"name": "This computer (mmap)", "host": "localhost", "port": 5432,
                    "dbname": "mmap", "sslmode": "prefer"}]


class NotOneRow(Exception):
    """A change would have touched no row, or several: nothing is committed."""


class BigFormRequest(Request):
    max_form_memory_size = FORM_LIMIT
    max_form_parts = 100_000


def qident(name: str) -> str:
    """A safely quoted SQL identifier for Postgres."""
    return '"' + (name or "").replace('"', '""') + '"'


def _safe_name(s: str) -> str:
    """Sanitize a string for use in a filename."""
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in (s or "")).strip("_") or "db"


def load_servers() -> List[Dict[str, Any]]:
    path = Path(os.environ.get("PGEDITOR_SERVERS", HERE / "instance" / "servers.json"))
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else DEFAULT_SERVERS


def _assignments(changes: Dict[str, Any]) -> Tuple[List[str], Dict[str, Any]]:
    """Bind names p0, p1...: a column name such as "Tm2 O3" cannot be one."""
    names = [f"p{i}" for i in range(len(changes))]
    return names, dict(zip(names, changes.values()))


def create_app(servers=None, instance_dir=None) -> Flask:
    app = Flask(__name__)
    app.request_class = BigFormRequest
    app.config.update(
        SECRET_KEY=secrets.token_hex(32),
        SESSION_COOKIE_NAME="pg_editor",
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("PGEDITOR_HTTPS") == "1",
        MAX_CONTENT_LENGTH=FORM_LIMIT,
    )
    app.jinja_env.globals.update(
        app_version=(HERE / "VERSION").read_text(encoding="utf-8").strip(),
        show=display_value,
        input_type_for_pg=input_type_for_pg,
        is_long_text=is_long_text,
    )
    servers = servers or load_servers()
    instance = Path(instance_dir or os.environ.get("PGEDITOR_INSTANCE", HERE / "instance"))
    instance.mkdir(parents=True, exist_ok=True)
    config_path = instance / "table_config.json"
    config_lock = threading.Lock()
    # passwords stay in this process's memory: run it as a single process
    logins: Dict[str, Dict[str, Any]] = {}
    failures: Dict[Tuple[int, str], List[float]] = {}

    def schema() -> str:
        return getattr(cfg, "DEFAULT_SCHEMA", "public")

    def qtable(table: str) -> str:
        return f"{qident(schema())}.{qident(table)}"

    # ----- sign-ins -----------------------------------------------------------

    def forget(login_id) -> None:
        entry = logins.pop(login_id, None)
        if entry:
            entry["engine"].dispose()

    def current_login():
        now = time.time()
        for login_id in [k for k, v in list(logins.items()) if now - v["seen"] > IDLE_LIMIT]:
            forget(login_id)
        entry = logins.get(session.get("login"))
        if entry:
            entry["seen"] = now
        return entry

    def to_login():
        path = request.path
        if request.method == "POST":
            flash("Nothing was saved: this page had expired. Please do it again.", "warning")
            path = url_for("tables")
        else:
            path = request.script_root + request.full_path.rstrip("?")
        session["next"] = path      # kept by us, never taken from the request
        return redirect(url_for("login"), 303)

    def signed_in(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            g.login = current_login()
            if not g.login:
                return to_login()
            return view(*args, **kwargs)
        return wrapper

    # ----- schema and column choices ------------------------------------------

    def crosswalk_path() -> Path:
        return instance / "crosswalks" / f"crosswalk-{_safe_name(g.login['dbname'])}.csv"

    def introspect() -> Dict[str, List[ColumnMeta]]:
        meta = load_schema(g.login["engine"], schema())
        save_crosswalk(str(crosswalk_path()), meta, schema())
        return meta

    def tables_meta() -> Dict[str, List[ColumnMeta]]:
        """From this database's crosswalk file, which is made if there is none."""
        path = crosswalk_path()
        return load_crosswalk(str(path)) if path.exists() else introspect()

    def columns_of(table_name: str) -> List[ColumnMeta]:
        meta = tables_meta()
        if table_name not in meta:
            abort(404)
        return meta[table_name]

    def editable_columns_of(table_name: str) -> List[ColumnMeta]:
        columns = columns_of(table_name)
        if PK_NAME not in [c.name for c in columns]:
            abort(403, f"{table_name} has no {PK_NAME} column, so it cannot be edited here.")
        return columns

    def get_table_config() -> Dict[str, Any]:
        try:
            return json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def set_table_config(table_name: str, value: Dict[str, Any]) -> None:
        with config_lock:
            conf = get_table_config()
            conf[table_name] = value
            temp = config_path.with_suffix(".tmp")
            temp.write_text(json.dumps(conf, indent=2, ensure_ascii=False), encoding="utf-8")
            temp.replace(config_path)

    def default_visibility(columns: List[ColumnMeta]) -> Tuple[List[str], List[str]]:
        """View: the first 10 columns besides the key. Edit: all of them."""
        non_pk = [c.name for c in columns if c.name != PK_NAME]
        return non_pk[:10], non_pk

    def visibility(table_name: str, columns: List[ColumnMeta]) -> Tuple[List[str], List[str]]:
        """(view_cols, edit_cols), without the key or columns that have gone."""
        default_view, default_edit = default_visibility(columns)
        conf = get_table_config().get(table_name, {})
        existing = {c.name for c in columns} - {PK_NAME}
        view_cols = [c for c in (conf.get("view_cols") or default_view) if c in existing]
        edit_cols = [c for c in (conf.get("edit_cols") or default_edit) if c in existing]
        return view_cols, edit_cols

    def chosen_edit_columns(table_name: str) -> List[ColumnMeta]:
        columns = editable_columns_of(table_name)
        _, edit_cols = visibility(table_name, columns)
        return [c for c in columns if c.name in edit_cols]

    # ----- requests -----------------------------------------------------------

    @app.before_request
    def check_csrf():
        if request.method == "POST":
            sent = request.form.get("csrf", "").encode()
            if not sent or not secrets.compare_digest(sent, session.get("csrf", "").encode()):
                return to_login()

    @app.context_processor
    def common():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        entry = g.get("login") or logins.get(session.get("login"))
        return dict(
            APP_LOGO=getattr(cfg, "APP_LOGO", ""),
            APP_TITLE=getattr(cfg, "APP_TITLE", ""),
            BANNER_BG=getattr(cfg, "BANNER_BG", "#0d6efd"),
            BANNER_FG=getattr(cfg, "BANNER_FG", "#ffffff"),
            BANNER_ACCENT=getattr(cfg, "BANNER_ACCENT", "#60a5fa"),
            csrf=session["csrf"],
            logged_in=bool(entry),
            signed_in_as=f"{entry['user']} on {entry['server']}" if entry else "",
            PK_NAME=PK_NAME,
        )

    @app.after_request
    def headers(response):
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    @app.errorhandler(SQLAlchemyError)
    def database_error(e):
        app.logger.warning("database error on %s: %s", request.path, e)
        return render_template("error.html", message=str(getattr(e, "orig", e)).strip()), 500

    @app.get("/")
    def home():
        return redirect(url_for("tables"))

    @app.get("/about")
    def about():
        return render_template("about.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            return render_template("login.html", servers=servers)
        index = request.form.get("server", type=int)
        if index is None or not 0 <= index < len(servers):
            abort(400)
        server = servers[index]
        user = request.form.get("user", "").strip()
        who = (index, user)
        recent = [t for t in failures.get(who, []) if time.time() - t < TRY_WINDOW]
        if len(recent) >= TRIES:
            flash("Too many failed sign-ins. Wait 15 minutes and try again.", "danger")
            return render_template("login.html", servers=servers), 429
        engine = get_engine(make_db_url(server, user, request.form.get("password", "")))
        try:
            ident = identify(engine)
        except SQLAlchemyError as e:
            engine.dispose()
            failures[who] = recent + [time.time()]
            app.logger.warning("sign-in failed for %r on %s: %s", user, server["name"], e)
            # on a public site, database messages go to the log only
            detail = ("Check the user name and password."
                      if app.config["SESSION_COOKIE_SECURE"] else str(getattr(e, "orig", e)).strip())
            flash(f"Sign-in failed. {detail}", "danger")
            return redirect(url_for("login"), 303)

        failures.pop(who, None)
        after = session.get("next")
        forget(session.get("login"))
        session.clear()
        session["login"] = secrets.token_hex(32)
        g.login = logins[session["login"]] = {
            "engine": engine, "server": server["name"], "dbname": server["dbname"],
            "user": user, "ident": ident, "seen": time.time(),
        }
        try:
            flash(f"Signed in. {len(tables_meta())} tables.", "success")
        except (SQLAlchemyError, OSError) as e:
            flash(f"Signed in, but loading the table list failed: {e}", "warning")
        return redirect(after or url_for("tables"), 303)

    @app.post("/logout")
    def logout():
        forget(session.get("login"))
        session.clear()
        flash("Signed out.", "info")
        return redirect(url_for("login"), 303)

    @app.get("/whoami")
    @signed_in
    def whoami():
        """Which database the app is connected to."""
        return render_template("whoami.html", ident=g.login["ident"], schema=schema(),
                               table_count=len(tables_meta()), path=crosswalk_path())

    @app.get("/tables")
    @signed_in
    def tables():
        names = sorted(tables_meta(), key=str.lower)
        return render_template("tables.html", table_names=names)

    @app.get("/introspect")
    @signed_in
    def introspect_page():
        current = tables_meta()
        path = crosswalk_path()
        return render_template(
            "introspect.html", ident=g.login["ident"], schema=schema(),
            crosswalk_path=str(path), crosswalk_exists=path.exists(),
            table_count=len(current), column_count=sum(len(v) for v in current.values()),
        )

    @app.post("/introspect")
    @signed_in
    def introspect_run():
        meta = introspect()
        cols = sum(len(v) for v in meta.values())
        flash(f"Introspected {len(meta)} tables ({cols} columns).", "success")
        return redirect(url_for("introspect_page"), 303)

    # ----- one table ----------------------------------------------------------

    @app.get("/table/<table_name>")
    @signed_in
    def table_page(table_name: str):
        columns = columns_of(table_name)
        has_pk = PK_NAME in [c.name for c in columns]

        tab = request.args.get("tab", "view")
        tab = tab if tab in ("view", "edit", "configure") else "view"
        # show Configure the first time a table is opened, unless a tab is asked for
        if table_name not in get_table_config():
            view_cols, edit_cols = default_visibility(columns)
            set_table_config(table_name, {"view_cols": view_cols, "edit_cols": edit_cols})
            if "tab" not in request.args and has_pk:
                tab = "configure"
        if tab == "edit" and not has_pk:
            tab = "view"
        view_cols, edit_cols = visibility(table_name, columns)

        page = max(request.args.get("page", 1, type=int), 1)
        page_size = int(getattr(cfg, "PAGE_SIZE", 25))
        per_page = request.args.get("per_page", page_size, type=int)
        if not 1 <= per_page <= max(PER_PAGE_OPTIONS):
            per_page = page_size
        editmode = request.args.get("editmode", "form")
        editmode = editmode if editmode in ("form", "grid") else "form"

        context: Dict[str, Any] = dict(
            table_name=table_name, tab=tab, editmode=editmode, columns=columns,
            view_cols=view_cols, edit_cols=edit_cols, has_pk=has_pk,
            page=page, page_size=page_size, per_page=per_page,
            per_page_options=PER_PAGE_OPTIONS,
            rows=[], total=None, last_page=None,
            grid_rows=[], grid_total=None, grid_pages=None, grid_start=0, grid_end=0,
            pk_values=[], record_no=None, record=None,
            prev_pk=None, next_pk=None, first_pk=None, last_pk=None,
        )
        tbl, pk = qtable(table_name), qident(PK_NAME)

        def fetch_page(conn, names, size):
            cols = ([PK_NAME] if has_pk else []) + names
            order = pk if has_pk else "ctid"
            rows = conn.execute(
                text(f"SELECT {', '.join(map(qident, cols))} FROM {tbl} "
                     f"ORDER BY {order} LIMIT :limit OFFSET :offset"),
                {"limit": size, "offset": (page - 1) * size},
            ).mappings().all()
            total = conn.execute(text(f"SELECT count(*) FROM {tbl}")).scalar_one()
            return rows, total, max((total + size - 1) // size, 1)

        if tab == "view":
            with g.login["engine"].connect() as conn:
                rows, total, last = fetch_page(conn, view_cols, page_size)
            context.update(rows=rows, total=total, last_page=last)

        elif tab == "edit" and editmode == "grid":
            with g.login["engine"].connect() as conn:
                rows, total, last = fetch_page(conn, edit_cols, per_page)
            start = (page - 1) * per_page
            context.update(grid_rows=rows, grid_total=total, grid_pages=last,
                           grid_start=start + 1 if rows else 0, grid_end=start + len(rows))

        elif tab == "edit":
            asked = request.args.get("record", "").strip()
            record_no = int(asked) if asked.isdecimal() else None
            record = None
            with g.login["engine"].connect() as conn:
                if record_no is not None:
                    select = ", ".join(map(qident, [PK_NAME] + edit_cols))
                    record = conn.execute(text(f"SELECT {select} FROM {tbl} WHERE {pk} = :pk"),
                                          {"pk": record_no}).mappings().first()
                if asked and record is None:
                    flash(f"There is no record {asked}. This form adds a new one.", "warning")
                    record_no = None
                first, last, count = conn.execute(
                    text(f"SELECT min({pk}), max({pk}), count(*) FROM {tbl}")).one()
                if record_no is not None:
                    context["prev_pk"] = conn.execute(
                        text(f"SELECT max({pk}) FROM {tbl} WHERE {pk} < :pk"),
                        {"pk": record_no}).scalar_one()
                    context["next_pk"] = conn.execute(
                        text(f"SELECT min({pk}) FROM {tbl} WHERE {pk} > :pk"),
                        {"pk": record_no}).scalar_one()
                if count <= MAX_PICK:
                    context["pk_values"] = conn.execute(
                        text(f"SELECT {pk} FROM {tbl} ORDER BY {pk}")).scalars().all()
            context.update(record_no=record_no, record=record, first_pk=first, last_pk=last,
                           pick_list=count <= MAX_PICK)

        return render_template("table.html", **context)

    def _update(conn, table_name: str, record_no: str, changes: Dict[str, Any]) -> None:
        names, params = _assignments(changes)
        sets = ", ".join(f"{qident(c)} = :{n}" for c, n in zip(changes, names))
        result = conn.execute(
            text(f"UPDATE {qtable(table_name)} SET {sets} WHERE {qident(PK_NAME)} = :pk"),
            {**params, "pk": record_no},
        )
        if result.rowcount != 1:
            raise NotOneRow(f"{PK_NAME} {record_no} matches {result.rowcount} rows.")

    @app.post("/table/<table_name>/save")
    @signed_in
    def table_save(table_name: str):
        columns = chosen_edit_columns(table_name)
        pk = request.form.get(PK_NAME, "").strip()
        changes = changed_values(columns, request.form, "f-")
        try:
            with g.login["engine"].begin() as conn:
                if not pk:
                    # only what was filled in, so the columns' defaults apply to the rest
                    names, params = _assignments(changes)
                    what = (f"({', '.join(map(qident, changes))}) "
                            f"VALUES ({', '.join(':' + n for n in names)})"
                            if changes else "DEFAULT VALUES")
                    pk = conn.execute(
                        text(f"INSERT INTO {qtable(table_name)} {what} RETURNING {qident(PK_NAME)}"),
                        params).scalar_one()
                    message = f"Added {PK_NAME} {pk}."
                elif changes:
                    _update(conn, table_name, pk, changes)
                    message = f"Saved {len(changes)} field(s)."
                else:
                    message = "Nothing had changed."
            flash(message, "success")
        except NotOneRow as e:
            flash(f"Nothing was saved. {e}", "danger")
        except SQLAlchemyError as e:
            flash(f"Save failed: {getattr(e, 'orig', e)}", "danger")
            if not pk:
                return redirect(url_for("table_page", table_name=table_name, tab="edit"), 303)
        return redirect(url_for("table_page", table_name=table_name, tab="edit", record=pk), 303)

    @app.post("/table/<table_name>/save_grid")
    @signed_in
    def table_save_grid(table_name: str):
        """Save the editable table view: only the cells that changed are written.

        Each cell is ``row-<pk>-<column>``, with what was shown in
        ``orig-row-<pk>-<column>``. All rows are saved, or none.
        """
        columns = chosen_edit_columns(table_name)
        rows = cells = 0
        try:
            with g.login["engine"].begin() as conn:
                for pk in request.form.getlist("pk"):
                    changes = changed_values(columns, request.form, f"row-{pk}-")
                    if changes:
                        _update(conn, table_name, pk, changes)
                        rows += 1
                        cells += len(changes)
            flash(f"Saved {cells} field(s) in {rows} record(s)." if rows
                  else "Nothing had changed.", "success" if rows else "info")
        except NotOneRow as e:
            flash(f"Nothing was saved. {e}", "danger")
        except SQLAlchemyError as e:
            flash(f"Nothing was saved: {getattr(e, 'orig', e)}", "danger")
        return redirect(url_for("table_page", table_name=table_name, tab="edit", editmode="grid",
                                page=request.form.get("page", "1"),
                                per_page=request.form.get("per_page") or None), 303)

    @app.post("/table/<table_name>/delete")
    @signed_in
    def table_delete(table_name: str):
        back = url_for("table_page", table_name=table_name, tab="edit")
        if not getattr(cfg, "ALLOW_DELETES", True):
            flash("Deletes are disabled by configuration.", "warning")
            return redirect(back, 303)
        editable_columns_of(table_name)
        record_no = request.form.get(PK_NAME, "").strip()
        if not record_no:
            flash(f"No {PK_NAME} provided.", "warning")
            return redirect(back, 303)
        try:
            with g.login["engine"].begin() as conn:
                result = conn.execute(
                    text(f"DELETE FROM {qtable(table_name)} WHERE {qident(PK_NAME)} = :pk"),
                    {"pk": record_no})
                if result.rowcount != 1:
                    raise NotOneRow(f"{PK_NAME} {record_no} matches {result.rowcount} rows.")
            flash(f"Deleted {PK_NAME} {record_no}.", "success")
        except NotOneRow as e:
            flash(f"Nothing was deleted. {e}", "danger")
        except SQLAlchemyError as e:
            flash(f"Delete failed: {getattr(e, 'orig', e)}", "danger")
        return redirect(back, 303)

    @app.post("/table/<table_name>/configure")
    @signed_in
    def table_configure(table_name: str):
        col_names = [c.name for c in columns_of(table_name) if c.name != PK_NAME]
        set_table_config(table_name, {
            key: [c for c in request.form.getlist(key) if c in col_names]
            for key in ("view_cols", "edit_cols")
        })
        flash("Saved column configuration.", "success")
        return redirect(url_for("table_page", table_name=table_name, tab="configure"), 303)

    return app


app = create_app()

if __name__ == "__main__":
    # For local dev (or use flask run)
    app.run(host="127.0.0.1", port=3010, debug=True)
