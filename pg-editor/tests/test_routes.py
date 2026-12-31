"""Route tests that need no database."""
from __future__ import annotations

from pathlib import Path

import pytest

from app import create_app

# nothing listens on port 1: signing in fails without a database
NOWHERE = [{"name": "Nowhere", "host": "127.0.0.1", "port": 1, "dbname": "x"}]
VERSION = (Path(__file__).resolve().parents[1] / "VERSION").read_text(encoding="utf-8").strip()


@pytest.fixture
def client(tmp_path):
    app = create_app(servers=NOWHERE, instance_dir=tmp_path)
    app.config.update(TESTING=True)
    with app.test_client() as c:
        yield c


def csrf(client):
    client.get("/login")
    with client.session_transaction() as s:
        return s["csrf"]


def test_home_redirects_to_tables(client):
    resp = client.get("/")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/tables")


def test_login_page_offers_the_servers_and_shows_the_version(client):
    page = client.get("/login").get_data(as_text=True)
    assert "Nowhere" in page
    assert f"pg-editor {VERSION}" in page
    assert 'name="host"' not in page       # visitors cannot choose a host to connect to


@pytest.mark.parametrize("path", ["/tables", "/table/anything", "/introspect", "/whoami"])
def test_pages_need_a_sign_in(client, path):
    resp = client.get(path)
    assert resp.status_code == 303
    assert "/login" in resp.headers["Location"]


@pytest.mark.parametrize("path", ["/introspect", "/table/a/save", "/table/a/save_grid",
                                  "/table/a/delete", "/table/a/configure", "/logout"])
def test_changes_need_a_sign_in_and_a_token(client, path):
    for data in ({}, {"csrf": csrf(client)}):
        resp = client.post(path, data=data)
        assert resp.status_code == 303
        assert "/login" in resp.headers["Location"]


def test_sign_in_failures_are_counted_and_then_blocked(client):
    form = {"csrf": csrf(client), "server": "0", "user": "x", "password": "x"}
    for _ in range(10):
        assert client.post("/login", data=form).status_code == 303
    assert client.post("/login", data=form).status_code == 429


def test_unknown_server_is_refused(client):
    assert client.post("/login", data={"csrf": csrf(client), "server": "7"}).status_code == 400
