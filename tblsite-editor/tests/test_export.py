"""The Word export, without a database or Box."""
import io
import subprocess
from pathlib import Path

import docx

import export_stories

SCRIPT = Path(__file__).resolve().parents[1] / "deploy" / "tblsite-box-put"
STORY = {"Story_ID": 7, "village_lo": "ບ້ານຈີມ", "village_en": "Ban Chim", "district": None,
         "province": "Luang Prabang", "Reviewed": True, "Interview_Date": "2026-01-14",
         "History_Settlement_Lo": "ກ\r\nຂ", "History_Settlement_En": "One\n\nTwo\x0b",
         "sites": [{"name": "Tham Sua", "short": "TS"}],
         "people": [{"roles": ["informant"], "Honorific_En": "Mr.", "Name_En": "A", "Age": 40},
                    {"roles": ["interviewer"], "Name_En": "B"}]}


def text_of(story):
    return [p.text for p in docx.Document(io.BytesIO(export_stories.document(story, "2027-01-01"))).paragraphs]


def test_lao_then_english_with_numbered_headings():
    lines = text_of(STORY)
    assert lines[0] == "ບ້ານຈີມ · Ban Chim" and "Reviewed: yes" in lines
    numbered = [line for line in lines if line[:2] in [f"{n}." for n in range(1, 9)]]
    assert len(numbered) == 16 and numbered[0].startswith("1. ຜູ້")
    assert numbered[12] == "5. Archaeological sites linked in MMAP database"
    english = lines[lines.index(numbered[8]):]
    assert english[1] == "Mr. A, age 40"
    assert english[3:5] == ["One", "Two"]
    assert "Tham Sua (TS)" in english and english[-1] == "14 January 2026" and "14 ມັງກອນ 2026" in lines


def test_file_names_are_the_lao_village_safe_and_distinct():
    stories = [STORY, dict(STORY, Story_ID=8), {"Story_ID": 9, "village_lo": "ກ/ຂ"},
               {"Story_ID": 10, "village_lo": None, "village_en": None}]
    assert export_stories.file_names(stories) == ["ບ້ານຈີມ.docx", "ບ້ານຈີມ 2.docx", "ກ ຂ.docx", "story 10.docx"]


def test_upload_script_takes_only_a_plain_docx_name():
    for bad in (["../x.docx"], ["a/b.docx"], ["-P.docx"], ["x.sh"], ["a.docx", "b"], []):
        assert subprocess.run(["bash", str(SCRIPT), *bad], capture_output=True, input=b"").returncode == 2


def test_export_reports_progress_and_stops_at_a_failure(monkeypatch):
    class Cursor:
        def __enter__(self):
            return None

        def __exit__(self, *_):
            return False

    class Log:
        def exception(self, *_):
            pass

    monkeypatch.setattr(export_stories.db, "transaction", lambda creds: Cursor())
    monkeypatch.setattr(export_stories, "load", lambda cur: [STORY, dict(STORY, Story_ID=8)])
    sent = []
    monkeypatch.setattr(export_stories, "put", lambda command, name, content: sent.append(name))
    job = export_stories.Export()
    assert job.start({}, [], Log())
    job.thread.join(20)
    state = job.status()
    assert (state["done"], state["total"], state["error"], state["running"]) == (2, 2, "", False)
    assert sent == ["ບ້ານຈີມ.docx", "ບ້ານຈີມ 2.docx"] and state["finished"]

    def fail(command, name, content):
        raise RuntimeError("no Box")

    monkeypatch.setattr(export_stories, "put", fail)
    job.start({}, [], Log())
    job.thread.join(20)
    state = job.status()
    assert state["done"] == 0 and "no Box" in state["error"] and not state["running"]
