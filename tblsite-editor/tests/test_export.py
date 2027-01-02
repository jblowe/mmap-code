"""The Word export, without a database or Box."""
import io
import re
import subprocess
import zipfile
from pathlib import Path

import docx
from docx.enum.section import WD_SECTION
from docx.oxml.ns import qn

import export_book
import export_stories

SCRIPT = Path(__file__).resolve().parents[1] / "deploy" / "tblsite-box-put"
STORY = {"Story_ID": 7, "village_lo": "ບ້ານກກກ", "village_en": "Village A", "district": None,
         "province": "Province A", "Reviewed": True, "Interview_Date": "2026-01-14",
         "History_Settlement_Lo": "ກ\r\nຂ", "History_Settlement_En": "One\n\nTwo\x0b",
         "sites": [{"name": "Site A", "short": "SA"}],
         "people": [{"roles": ["informant"], "Honorific_En": "Mr.", "Name_En": "A", "Age": 40},
                    {"roles": ["interviewer"], "Name_En": "B"}]}


def text_of(story):
    return [p.text for p in docx.Document(io.BytesIO(export_stories.document(story, "2027-01-01"))).paragraphs]


def test_lao_then_english_with_numbered_headings():
    lines = text_of(STORY)
    assert lines[0] == "ບ້ານກກກ · Village A" and lines[1] == "Province A · Reviewed: yes · Exported: 2027-01-01"
    numbered = [line for line in lines if line[:2] in [f"{n}." for n in range(1, 9)]]
    assert len(numbered) == 16 and numbered[0].startswith("1. ຜູ້")
    assert numbered[12] == "5. Archaeological sites linked in MMAP database"
    english = lines[lines.index(numbered[8]):]
    assert english[1] == "Mr. A, age 40"
    assert english[3:5] == ["One", "Two"]
    assert "Site A (SA)" in english and english[-1] == "14 January 2026" and "14 ມັງກອນ 2026" in lines


def test_file_names_are_the_lao_village_safe_and_distinct():
    stories = [STORY, dict(STORY, Story_ID=8), {"Story_ID": 9, "village_lo": "ກ/ຂ"},
               {"Story_ID": 10, "village_lo": None, "village_en": None}]
    assert export_stories.file_names(stories) == ["ບ້ານກກກ.docx", "ບ້ານກກກ 2.docx", "ກ ຂ.docx", "story 10.docx"]


def test_no_font_is_named_and_the_complex_script_is_lao():
    for data in (export_stories.document(STORY), export_book.book([STORY], sorted)):
        parts = zipfile.ZipFile(io.BytesIO(data))
        body, styles, settings = (parts.read(f"word/{n}.xml").decode() for n in ("document", "styles", "settings"))
        assert "<w:rFonts" not in body
        for name in ("Normal", "Heading 1", "Heading 2"):     # a named font has no "Theme" in its slot
            fonts = docx.Document(io.BytesIO(data)).styles[name].element.rPr
            found = [] if fonts is None or fonts.rFonts is None else fonts.rFonts.attrib
            assert all(slot.endswith(("Theme", "cstheme")) for slot in found)
        assert 'w:bidi="lo-LA"' in styles and re.search(r'<w:themeFontLang [^>]*w:bidi="lo-LA"', settings)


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
    monkeypatch.setattr(export_stories, "lao_order", lambda cur, names: sorted(names))
    monkeypatch.setattr(export_book, "database_names", lambda cur: {})
    sent = []
    monkeypatch.setattr(export_stories, "put", lambda command, name, content: sent.append(name))
    job = export_stories.Export()
    assert job.start({}, [], Log())
    job.thread.join(20)
    state = job.status()
    assert (state["done"], state["total"], state["error"], state["running"]) == (3, 3, "", False)
    assert sent == ["ບ້ານກກກ.docx", "ບ້ານກກກ 2.docx", "00 MMAP village stories.docx"] and state["finished"]

    def fail(command, name, content):
        raise RuntimeError("no Box")

    monkeypatch.setattr(export_stories, "put", fail)
    job.start({}, [], Log())
    job.thread.join(20)
    state = job.status()
    assert state["done"] == 0 and "no Box" in state["error"] and not state["running"]


def test_index_names_come_from_the_database_and_the_story_text():
    story = dict(STORY, Archaeological_Sites_Lo="- ຖໍ້າກຂຄ", History_Settlement_En=(
        "The village lies by the Blue River. Mr. Abel Kay found Tham Abc in June."),
        History_Settlement_Lo="ທ່ານ ກກ ຂຂ ໄດ້ໄປ ຫ້ວຍຄງຈເປັນ")
    known = export_book.terms([story])
    english = {(c, name) for c, name, _ in known["En"]}
    assert {("people", "Abel Kay"), ("places", "Tham Abc"), ("places", "Blue River"),
            ("places", "Village A"), ("places", "Site A")} <= english
    assert not {name for _, name in english} & {"The", "June", "Mr"}
    lao = {(c, name) for c, name, _ in known["Lo"]}
    assert {("places", "ຖໍ້າກຂຄ"), ("places", "ຫ້ວຍຄງຈ"), ("people", "ກກ ຂຂ")} <= lao


def test_a_one_word_lao_name_that_is_also_a_word_needs_a_title():
    story = dict(STORY, people=[{"roles": ["informant"], "Honorific_Lo": "ທ່ານ", "Name_Lo": "ກຂ",
                                 "Name_En": "C"}])
    known = export_book.terms([story])["Lo"]
    named = lambda text: {known[i][1] for i in export_book.found_in(text, known, "Lo")}
    assert "ກຂ" not in named("ຄໍາກຂຄງຢູ່ນີ້")
    assert "ກຂ" in named("ທ່ານ ກຂ, ອາຍຸ 40 ປີ")


def test_book_has_its_parts_page_numbering_and_index():
    stories = [STORY, dict(STORY, Story_ID=8, village_lo="ບ້ານຂຂຂ", village_en="Village B")]
    data = export_book.book(stories, sorted, "2027-01-01")
    doc = docx.Document(io.BytesIO(data))
    assert len(doc.sections) == 5           # title, front, two stories, index
    assert [s.header.paragraphs[0].text for s in doc.sections][2] == "ບ້ານກກກ\tVillage A"
    numbers = [s._sectPr.find(qn("w:pgNumType")) for s in doc.sections]
    assert numbers[0] is None and numbers[1].get(qn("w:fmt")) == "lowerRoman"
    assert [n.get(qn("w:start")) for n in numbers[2:]] == ["1", None, None]
    assert all(s.start_type == WD_SECTION.ODD_PAGE for s in doc.sections[1:])
    lines = [p.text for p in doc.paragraphs]
    assert "Index of Proper Names" in lines and any(line.startswith("Site A\t") for line in lines)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        body, settings = z.read("word/document.xml").decode(), z.read("word/settings.xml").decode()
    marks = set(re.findall(r'w:bookmarkStart [^>]*w:name="(_mmap\d+)"', body))
    assert set(re.findall(r"PAGEREF (_mmap\d+)", body)) <= marks and "updateFields" in settings
    # Word's own index: a marker on the name, and an INDEX field that collects that type
    assert 'XE "Site A" \\f "e"' in body and 'INDEX \\f "e"' in body and 'XE "Village A" \\f "e"' in body
