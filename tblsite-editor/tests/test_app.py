"""
Field rules run anywhere. The database tests write to tblSite, so they run only
against a throwaway copy whose name contains "test":

    TBLSITE_TEST_DB=tblsite_editor_test pytest
"""
import os
import re
import sys
from pathlib import Path

import pytest
from werkzeug.datastructures import MultiDict

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fields  # noqa: E402

BOX = {"column": "Cave", "label": "Cave", "kind": "checkbox"}
ACCESS = {"column": "Acces", "label": "Accessibility", "kind": "multiselect",
          "choices": [["In village", "In village"], ["Boat", "Boat"]]}


def test_checkbox_is_minus_one():
    assert fields.to_form(BOX, -1.0) == "1"
    assert fields.to_form(BOX, None) == "0"
    assert fields.to_db(BOX, "1", "real") == -1
    assert fields.to_db(BOX, "0", "real") == 0


def test_multiselect_round_trip_and_older_values():
    assert fields.parse_multi('{"In village","Boat"}') == ["In village", "Boat"]
    assert fields.parse_multi("by road") == ["by road"]
    assert fields.format_multi(["Boat", "In village"], ACCESS["choices"]) == '{"In village","Boat"}'
    form = MultiDict([("orig-Acces", "by road"), ("Acces", "by road")])
    assert fields.submitted(ACCESS, form) == ("by road", "by road")


def test_numbers_are_checked():
    number = {"column": "DimenA", "label": "A", "kind": "text"}
    assert fields.to_db(number, "2.5", "real") == 2.5
    with pytest.raises(ValueError):
        fields.to_db(number, "about 3", "real")


def test_dates_show_as_iso_8601():
    assert fields.iso_date("12/30/2019") == "2019-12-30"
    assert fields.iso_date("1/2/17 2:37:39 PM") == "2017-01-02T14:37:39"
    assert fields.iso_date("3/20/2005 12:48:00 AM") == "2005-03-20T00:48:00"
    assert fields.iso_date("2026/05/01") == "2026-05-01"
    assert fields.iso_date("about May") == "about May"
    assert fields.iso_date(None) == ""


def test_dates_sort_across_both_formats():
    keys = [fields.date_key(d) for d in ("4/8/2006", "1/2/17 2:37:39 PM", "2026/05/01", "soon")]
    assert keys == ["2006-04-08T00:00:00", "2017-01-02T14:37:39", "2026-05-01T00:00:00", ""]


def test_dates_and_timestamps_are_read_only():
    text = {"column": "x", "label": "x", "kind": "text"}
    assert fields.read_only(text, "timestamp without time zone")
    assert fields.read_only(text, "date")
    assert fields.read_only({"kind": "date"}, "text")      # Site_Date
    assert fields.read_only({"kind": "photo"}, "text")
    assert not fields.read_only(text, "text")


def test_footer_keeps_the_app_version_on_pages_with_a_record_version():
    from flask import render_template_string, session

    from app import create_app

    app = create_app([{"name": "x", "host": "localhost", "dbname": "x"}])
    number = (Path(__file__).resolve().parents[1] / "VERSION").read_text(encoding="utf-8").strip()
    with app.test_request_context("/"):
        session["csrf"] = "x"
        page = render_template_string('{% extends "base.html" %}', version="5254693")
    assert f"tblsite-editor {number}</footer>" in page


DBNAME = os.environ.get("TBLSITE_TEST_DB", "")
needs_db = pytest.mark.skipif("test" not in DBNAME, reason="set TBLSITE_TEST_DB to a throwaway copy")


def browser_post(html):
    """What a browser would send for the edit form if nothing were touched."""
    from html.parser import HTMLParser

    class Form(HTMLParser):
        def __init__(self):
            super().__init__()
            self.data, self.inside, self.area, self.select, self.first = MultiDict(), False, None, None, None

        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            if tag == "form":
                self.inside = a.get("id") == "site-form"
            if not self.inside:
                return
            if tag == "input" and a.get("name"):
                if a.get("type") != "checkbox" or "checked" in a:
                    self.data.add(a["name"], a.get("value") or "")
            elif tag == "textarea":
                self.area, self.text = a["name"], ""
            elif tag == "select":
                self.select, self.first, self.chosen = a["name"], None, None
            elif tag == "option":
                if self.first is None:
                    self.first = a.get("value") or ""
                if "selected" in a:
                    self.chosen = a.get("value") or ""

        def handle_data(self, data):
            if self.area:
                self.text += data

        def handle_endtag(self, tag):
            if tag == "textarea" and self.area:
                text = self.text[1:] if self.text.startswith("\n") else self.text
                self.data.add(self.area, text.replace("\n", "\r\n"))
                self.area = None
            elif tag == "select" and self.select:
                self.data.add(self.select, self.first if self.chosen is None else self.chosen)
                self.select = None
            elif tag == "form":
                self.inside = False

    parser = Form()
    # browsers turn every line ending into \n before reading a page
    parser.feed(html.replace("\r\n", "\n").replace("\r", "\n"))
    return parser.data


@pytest.fixture
def client():
    from app import create_app
    app = create_app([{"name": "test", "host": "localhost", "port": 5432, "dbname": DBNAME}])
    app.config["INFO_TTL"] = 0          # some tests change the database under it
    client = app.test_client()
    page = client.get("/login").get_data(as_text=True)
    token = re.search(r'name="csrf" value="(\w+)"', page).group(1)
    reply = client.post("/login", data={"csrf": token, "server": "0", "user": os.environ["USER"]})
    assert reply.status_code == 302
    return client


def query(statement, *args):
    import db
    with db.transaction({"host": "localhost", "dbname": DBNAME}) as cur:
        cur.execute(statement, args)
        return cur.fetchall() if cur.description else []


def row(record_no):
    return query('SELECT to_jsonb(t) AS r FROM "tblSite" t WHERE "Record_No" = %s', record_no)[0]["r"]


@needs_db
def test_saving_untouched_records_changes_nothing(client):
    """Every record: open it, press Save, compare the row."""
    numbers = [r["Record_No"] for r in query('SELECT "Record_No" FROM "tblSite"')]
    changed = []
    for n in numbers:
        before = row(n)
        data = browser_post(client.get(f"/site/{n}").get_data(as_text=True))
        reply = client.post(f"/site/{n}", data=data, follow_redirects=True)
        if "Nothing had changed." not in reply.get_data(as_text=True) or row(n) != before:
            changed.append(n)
    assert changed == []


@needs_db
def test_list_shows_every_site_and_records_step_by_name(client):
    ids = [r["Record_No"] for r in query('SELECT "Record_No" FROM "tblSite" '
                                         'ORDER BY lower("Site_Name"), "Record_No"')]
    page = client.get("/").get_data(as_text=True)
    assert page.count("data-record=") == len(ids) and "<th>Province" not in page
    middle = client.get(f"/site/{ids[1]}").get_data(as_text=True)
    assert f'id="previous" href="/site/{ids[0]}"' in middle and f'id="next" href="/site/{ids[2]}"' in middle
    assert 'id="previous" href' not in client.get(f"/site/{ids[0]}").get_data(as_text=True)


@needs_db
def test_add_edit_conflict_history_accept_delete(client):
    scenario(client, triggers=True)


@needs_db
def test_works_without_triggers(client):
    names = ("tblSite_stamp", "tblSite_keep_deleted")
    for name in names:
        query(f'ALTER TABLE "tblSite" DISABLE TRIGGER "{name}"')
    try:
        scenario(client, triggers=False)
    finally:
        for name in names:
            query(f'ALTER TABLE "tblSite" ENABLE TRIGGER "{name}"')


def scenario(client, triggers):
    token = re.search(r'name="csrf" value="(\w+)"', client.get("/site/new").get_data(as_text=True)).group(1)
    data = browser_post(client.get("/site/new").get_data(as_text=True))
    assert "Site_Date" not in data and "orig-Site_Date" not in data
    data["Site_Name"] = "Test <cave> & co"
    data["Site_Date"] = "1999-01-01"        # a forged date must be ignored
    data["Photo"] = "forged.jpg"
    data["Cave"] = "1"
    data.setlist("Acces", ["Boat", "In village"])
    reply = client.post("/site/new", data=data)
    assert reply.status_code == 302
    n = int(reply.headers["Location"].rsplit("/", 1)[1])
    added = row(n)
    assert added["Cave"] == -1 and added["Rockshelt"] == 0 and added["Acces"] == '{"In village","Boat"}'
    assert added["Initial_Date"] and added["Last_Modified"] and added["Photo"] is None
    assert "readonly" not in client.get(f"/site/{n}").get_data(as_text=True)

    query('UPDATE "tblSite" SET "Last_Modified" = %s WHERE "Record_No" = %s', "2000-01-01", n)
    first = browser_post(client.get(f"/site/{n}").get_data(as_text=True))
    second = first.copy()
    village = query('SELECT "Location_ID" AS id, "Village_Name" AS name FROM "tblVillage" ORDER BY 1 LIMIT 1')[0]
    first["Village_ID"] = str(village["id"])
    first["Site_Date"] = "1999-01-01"
    assert client.post(f"/site/{n}", data=first).status_code == 302
    second["Site_Short"] = "short"
    reply = client.post(f"/site/{n}", data=second).get_data(as_text=True)
    assert "Not saved" in reply and row(n)["Site_Short"] is None
    again = browser_post(reply)
    assert client.post(f"/site/{n}", data=again).status_code == 302
    assert (row(n)["Site_Short"], row(n)["Village_ID"]) == ("short", village["id"])

    assert not row(n)["Last_Modified"].startswith("2000")
    assert row(n)["Site_Date"] == added["Site_Date"] != "1999-01-01"
    history = client.get(f"/site/{n}/history").get_data(as_text=True)
    assert (village["name"] in history) == triggers

    query('UPDATE "tblSite" SET "Load_Status" = %s WHERE "Record_No" = %s', "new", n)
    client.post(f"/site/{n}/accept", data={"csrf": token})
    assert row(n)["Load_Status"] is None

    data = browser_post(client.get(f"/site/{n}").get_data(as_text=True))
    data["DimenA"] = "wide"
    assert "is not a number" in client.post(f"/site/{n}", data=data).get_data(as_text=True)

    page = client.get(f"/site/{n}/delete").get_data(as_text=True)
    version = re.search(r'name="version" value="(\d+)"', page).group(1)
    assert client.post(f"/site/{n}/delete", data={"version": version}).status_code == 303   # no token
    assert row(n)["Site_Name"]
    client.post(f"/site/{n}/delete", data={"csrf": token, "version": version})
    assert client.get(f"/site/{n}").status_code == 404
    kept = query('SELECT old_row, changed_by FROM "tblSite_history" WHERE "Record_No" = %s '
                 'ORDER BY history_id DESC LIMIT 1', n)
    if triggers:
        assert kept[0]["old_row"]["Village_ID"] == village["id"] and kept[0]["changed_by"]
    else:
        assert kept == []


def story_post(client, story_id):
    page = client.get(f"/story/{story_id}").get_data(as_text=True)
    return browser_post(page.replace('id="story-form"', 'id="site-form"'))


def story_row(story_id):
    return query('SELECT to_jsonb(t) AS r FROM "tblStories" t WHERE "Story_ID" = %s', story_id)[0]["r"]


@needs_db
def test_saving_untouched_stories_changes_nothing(client):
    for r in query('SELECT "Story_ID" AS n FROM "tblStories"'):
        before = story_row(r["n"])
        reply = client.post(f"/story/{r['n']}", data=story_post(client, r["n"]), follow_redirects=True)
        assert "Nothing had changed." in reply.get_data(as_text=True) and story_row(r["n"]) == before


@needs_db
def test_story_link_edit_and_conflict(client):
    n = query('SELECT s."Story_ID" AS n FROM "tblStories" s JOIN "tblSite" t USING ("Village_ID") ORDER BY 1 LIMIT 1')[0]["n"]
    assert f'href="/story/{n}">story</a>' in client.get("/").get_data(as_text=True)
    query('UPDATE "tblStories" SET "Reviewed" = false WHERE "Story_ID" = %s', n)
    before = story_row(n)
    first, second = story_post(client, n), story_post(client, n)
    try:
        first["Title_Lo"] = "ທົດສອບ <b>"
        first["Surveyed_Sites_En"] = "one\r\ntwo"
        first["Translation_Note"] = "Checked by a reader."
        assert client.post(f"/story/{n}", data=first).status_code == 302
        after = story_row(n)
        assert (after["Title_Lo"], after["Surveyed_Sites_En"]) == ("ທົດສອບ <b>", "one\ntwo")
        assert {k for k in after if after[k] != before[k]} == {"Title_Lo", "Surveyed_Sites_En", "Translation_Note"}

        second["Title_En"] = "mine"
        reply = client.post(f"/story/{n}", data=second).get_data(as_text=True)
        assert "Not saved" in reply and story_row(n)["Title_En"] == before["Title_En"]
        again = browser_post(reply.replace('id="story-form"', 'id="site-form"'))
        assert client.post(f"/story/{n}", data=again).status_code == 302
        now = story_row(n)
        assert (now["Title_En"], now["Title_Lo"]) == ("mine", "ທົດສອບ <b>")

        assert now["Reviewed"] is False
        data = story_post(client, n)
        data["Reviewed"] = "1"
        assert client.post(f"/story/{n}", data=data).status_code == 302 and story_row(n)["Reviewed"] is True
        data = story_post(client, n)
        assert data["Reviewed"] == "1"
        del data["Reviewed"]
        assert client.post(f"/story/{n}", data=data).status_code == 302 and story_row(n)["Reviewed"] is False
    finally:
        query('UPDATE "tblStories" SET "Title_Lo" = %s, "Title_En" = %s, "Surveyed_Sites_En" = %s, "Reviewed" = false, "Translation_Note" = %s '
              'WHERE "Story_ID" = %s', before["Title_Lo"], before["Title_En"], before["Surveyed_Sites_En"], before["Translation_Note"], n)
    assert client.get("/story/999999").status_code == 404


@needs_db
def test_story_date_and_people(client):
    n, pid = [(r["s"], r["p"]) for r in query(
        'SELECT "Story_ID" AS s, "Participant_ID" AS p FROM "tblStoryParticipants" '
        'WHERE "Role" = %s ORDER BY 1, 2 LIMIT 1', "informant")][0]

    def person():
        return query('SELECT to_jsonb(t) AS r FROM "tblParticipants" t WHERE "Participant_ID" = %s', pid)[0]["r"]

    before, story_before = person(), story_row(n)
    stale = story_post(client, n)
    try:
        data = story_post(client, n)
        data[f"p{pid}-Called_Lo"] = "ທ້າວ ທົດສອບ"
        data[f"p{pid}-Age"] = "61"
        data["Interview_Date"] = "2026-01-02"
        data["Editor_Notes"] = "note"
        assert client.post(f"/story/{n}", data=data).status_code == 302
        assert (person()["Name_Lo"], person()["Age"]) == ("ທ້າວ ທົດສອບ", 61)
        assert (story_row(n)["Interview_Date"], story_row(n)["Editor_Notes"]) == ("2026-01-02", "note")

        stale[f"p{pid}-Called_En"] = "late"
        assert "Not saved" in client.post(f"/story/{n}", data=stale).get_data(as_text=True)
        assert person()["Name_En"] == before["Name_En"]

        data = story_post(client, n)
        data[f"p{pid}-Age"] = "old"
        assert "not a whole number" in client.post(f"/story/{n}", data=data).get_data(as_text=True)
        assert person()["Age"] == 61
    finally:
        query('UPDATE "tblParticipants" SET "Name_Lo" = %s, "Age" = %s WHERE "Participant_ID" = %s',
              before["Name_Lo"], before["Age"], pid)
        query('UPDATE "tblStories" SET "Interview_Date" = %s, "Editor_Notes" = %s WHERE "Story_ID" = %s',
              story_before["Interview_Date"], story_before["Editor_Notes"], n)


@needs_db
def test_add_and_remove_people(client):
    n = query('SELECT "Story_ID" AS n FROM "tblStories" ORDER BY 1 LIMIT 1')[0]["n"]

    def links():
        return {(r["p"], r["r"]) for r in query('SELECT "Participant_ID" AS p, "Role" AS r '
                                                'FROM "tblStoryParticipants" WHERE "Story_ID" = %s', n)}

    def exists(pid):
        return bool(query('SELECT 1 AS x FROM "tblParticipants" WHERE "Participant_ID" = %s', pid))

    start = links()
    for role in ("interviewer", "informant"):
        data = story_post(client, n)
        data["do"] = f"add:{role}"
        assert client.post(f"/story/{n}", data=data).status_code == 302
        [(pid, added)] = links() - start
        assert added == role
        data = story_post(client, n)
        data[f"p{pid}-Called_En"] = "Test person"
        data["do"] = f"remove:{role}:{pid}"
        reply = client.post(f"/story/{n}", data=data, follow_redirects=True).get_data(as_text=True)
        assert "details were deleted" in reply and links() == start and not exists(pid)

    # a known person is only unlinked while another story still has them
    page = client.get(f"/story/{n}").get_data(as_text=True)
    known = re.search(r'name="who-informant".*?<option value="(\d+)">', page, re.S).group(1)
    data = story_post(client, n)
    data["who-informant"], data["do"] = known, "add:informant"
    assert client.post(f"/story/{n}", data=data).status_code == 302
    assert links() - start == {(int(known), "informant")}
    stale = story_post(client, n)
    data = story_post(client, n)
    data["do"] = f"remove:informant:{known}"
    assert client.post(f"/story/{n}", data=data).status_code == 302
    assert links() == start and exists(int(known))
    assert "Not saved" in client.post(f"/story/{n}", data=stale).get_data(as_text=True)


@needs_db
def test_expired_page_leads_back_after_sign_in(client):
    from app import create_app
    n = query('SELECT "Story_ID" AS n FROM "tblStories" ORDER BY 1 LIMIT 1')[0]["n"]
    data = story_post(client, n)
    data["Title_En"] = "typed before the restart"
    before = story_row(n)
    restarted = create_app([{"name": "test", "host": "localhost", "port": 5432, "dbname": DBNAME}])
    other = restarted.test_client()
    reply = other.post(f"/story/{n}", data=data)
    assert reply.status_code == 303 and reply.headers["Location"] == "/login" and story_row(n) == before
    token = re.search(r'name="csrf" value="(\w+)"', other.get("/login").get_data(as_text=True)).group(1)
    reply = other.post("/login", data={"csrf": token, "server": "0", "user": os.environ["USER"]})
    assert reply.headers["Location"] == f"/story/{n}"
    assert 'data-restore="1"' in other.get(f"/story/{n}").get_data(as_text=True)
    assert 'data-restore="1"' not in other.get(f"/story/{n}").get_data(as_text=True)


@needs_db
def test_connection_is_kept_and_recovers(client, monkeypatch):
    import psycopg2

    import db
    opened, real = [], psycopg2.connect

    def counted(*args, **kwargs):
        opened.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(db.psycopg2, "connect", counted)
    for url in ("/", "/", "/"):
        assert client.get(url).status_code == 200
    assert opened == []                              # the one from signing in

    # the server drops it, as it does to one left idle
    query("SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
          "WHERE application_name = 'tblsite-editor' AND datname = %s AND pid <> pg_backend_pid()", DBNAME)
    opened.clear()
    monkeypatch.setattr(db, "PING_AFTER", -1)
    assert client.get("/").status_code == 200 and opened == [1]


@needs_db
def test_repeated_name_or_short_id_is_declined(client):
    script = Path(__file__).resolve().parents[2] / "mmap-solr/database/2027-01-01_lookalike_names.sql"
    for column, rule in (("Site_Short", "lower(regexp_replace(\"Site_Short\", '[^[:alnum:]]', '', 'g'))"),
                         ("Site_Name", "lower(regexp_replace(\"Site_Name\", '[^[:alnum:]]', '', 'g'))")):
        # the copy may still have duplicates, which the indexes would refuse
        query(f'UPDATE "tblSite" SET "{column}" = "{column}" || \' x\' || "Record_No" WHERE "Record_No" IN '
              f'(SELECT "Record_No" FROM (SELECT "Record_No", row_number() OVER (PARTITION BY {rule.replace("%", "%%")} '
              f'ORDER BY "Record_No") AS n FROM "tblSite" WHERE "{column}" <> \'\') d WHERE n > 1)')
    query("".join(l for l in script.read_text().splitlines(True)
                  if l.strip() not in ("BEGIN;", "COMMIT;")))
    try:
        first, second = query('SELECT "Record_No" AS n, "Site_Name" AS name, "Site_Short" AS short FROM "tblSite" '
                              'WHERE "Site_Short" <> \'\' ORDER BY 1 LIMIT 2')
        data = browser_post(client.get(f"/site/{second['n']}").get_data(as_text=True))
        for column, value in (("Site_Name", first["name"].upper().replace(" ", "")),
                              ("Site_Short", first["short"].swapcase())):
            attempt = data.copy()
            attempt[column] = value
            page = client.post(f"/site/{second['n']}", data=attempt).get_data(as_text=True)
            assert f"Nothing was saved. Record {first['n']}" in page
            assert row(second["n"])[column] == second["name" if column == "Site_Name" else "short"]
        # stray spaces are refused, not removed
        for value in (" Spaced out", "Spaced out ", "Spaced  out"):
            attempt = dict(data, Site_Name=value)
            page = client.post(f"/site/{second['n']}", data=attempt).get_data(as_text=True)
            assert "two spaces together" in page and row(second["n"])["Site_Name"] == second["name"]
        new = browser_post(client.get("/site/new").get_data(as_text=True))
        new["Site_Name"] = first["name"]
        assert f"Record {first['n']}" in client.post("/site/new", data=new).get_data(as_text=True)
    finally:
        query('DROP INDEX "tblSite_name_unique", "tblSite_short_unique", "tblVillage_name_unique"')
        query('ALTER TABLE "tblSite" DROP CONSTRAINT "tblSite_name_spaces", DROP CONSTRAINT "tblSite_short_spaces"')
        query('ALTER TABLE "tblVillage" DROP CONSTRAINT "tblVillage_name_spaces"')


@needs_db
def test_village_is_picked_by_id(client):
    one, two = query('SELECT "Location_ID" AS id, "Village_Name" AS name FROM "tblVillage" ORDER BY 1 LIMIT 2')
    data = browser_post(client.get("/site/new").get_data(as_text=True))
    data["Site_Name"], data["Village_ID"] = "Village test site", str(one["id"])
    n = int(client.post("/site/new", data=data).headers["Location"].rsplit("/", 1)[1])
    try:
        assert (row(n)["Village_ID"], row(n).get("Vill_Name", one["name"])) == (one["id"], one["name"])
        data = browser_post(client.get(f"/site/{n}").get_data(as_text=True))
        data["Village_ID"] = str(two["id"])
        assert client.post(f"/site/{n}", data=data).status_code == 302
        assert (row(n)["Village_ID"], row(n).get("Vill_Name", two["name"])) == (two["id"], two["name"])
    finally:
        query('DELETE FROM "tblSite" WHERE "Record_No" = %s', n)


@needs_db
def test_story_village_and_links(client):
    n = query('SELECT "Story_ID" AS n FROM "tblStories" ORDER BY 1 LIMIT 1')[0]["n"]
    before = story_row(n)
    other = query('SELECT "Village_ID" AS id FROM "tblSite" WHERE "Village_ID" <> %s ORDER BY "Record_No" LIMIT 1',
                  before["Village_ID"])[0]["id"]
    site = query('SELECT "Record_No" AS n FROM "tblSite" WHERE "Village_ID" = %s ORDER BY 1 LIMIT 1', other)[0]["n"]
    try:
        data = story_post(client, n)
        data["Village_ID"] = str(other)
        assert client.post(f"/story/{n}", data=data).status_code == 302
        assert story_row(n)["Village_ID"] == other
        name = query('SELECT "Village_Name" AS v FROM "tblVillage" WHERE "Location_ID" = %s', other)[0]["v"]
        assert story_row(n).get("Village_Name_En", name) == name
        listed = client.get("/").get_data(as_text=True)
        assert f'href="/story/{n}">story</a>' in listed.split(f'data-record="{site}"')[1].split("</tr>")[0]
        if 'name="Village_Lo"' in client.get(f"/story/{n}").get_data(as_text=True):
            lao = 'SELECT "Village_Name_Lo" AS v FROM "tblVillage" WHERE "Location_ID" = %s'
            own = query(lao, before["Village_ID"])[0]["v"]
            data = story_post(client, n)          # move back and correct the Lao name in one save
            data["Village_ID"], data["Village_Lo"] = str(before["Village_ID"]), "ທົດສອບ"
            assert client.post(f"/story/{n}", data=data).status_code == 302
            assert query(lao, before["Village_ID"])[0]["v"] == "ທົດສອບ"
            query('UPDATE "tblVillage" SET "Village_Name_Lo" = %s WHERE "Location_ID" = %s', own, before["Village_ID"])
        data = story_post(client, n)
        data["Village_ID"] = ""
        assert "Choose a village" in client.post(f"/story/{n}", data=data).get_data(as_text=True)
    finally:
        kept = [c for c in ("Village_ID", "Village_Name_En", "Village_Name_Lo") if c in before]
        query('UPDATE "tblStories" SET ' + ", ".join(f'"{c}" = %s' for c in kept) + ' WHERE "Story_ID" = %s',
              *[before[c] for c in kept], n)
