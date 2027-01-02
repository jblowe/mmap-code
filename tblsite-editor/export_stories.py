"""Every story as a Word document, Lao then English, copied to Box.

The app runs where there is no Box folder, so each document is handed to a small
script (deploy/tblsite-box-put) that sends it there with rclone.
"""
import io
import re
import subprocess
import threading
import unicodedata
from datetime import date, datetime, timedelta, timezone

import docx
from docx.enum.text import WD_BREAK
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

import db

LAOS_TIME = timezone(timedelta(hours=7))
LAO_FONT, LATIN_FONT = "Phetsarath OT", "Times New Roman"
LAO_MONTHS = ("ມັງກອນ ກຸມພາ ມີນາ ເມສາ ພຶດສະພາ ມິຖຸນາ "
              "ກໍລະກົດ ສິງຫາ ກັນຍາ ຕຸລາ ພະຈິກ ທັນວາ").split()

# (what goes under it, Lao heading, English heading), numbered in this order.
# The Lao wording is that of the documents the stories came from.
SECTIONS = [
    ("informant", "ຜູ້ໃຫ້ຂໍ້ມູນ", "Names, ages, occupations of informants"),
    ("History_Settlement", "ຄວາມເປັນມາຂອງການຕັ້ງຖິ່ນຖານ, ຄວາມເປັນເຈົ້າຂອງພື້ນທີ່, ການນໍາໃຊ້ພື້ນທີ່ ແລະ ຂອບເຂດອ້ອມຮອບ",
     "History of settlement, ownership, and uses of site and surrounding area"),
    ("Archaeological_Sites", "ແຫຼ່ງບູຮານວິທະຍາ", "Archaeological sites reported"),
    ("Surveyed_Sites", "ແຫຼ່ງບູຮານວິທະຍາທີ່ໄດ້ທໍາການສໍາຫຼວດ", "Archaeological sites surveyed"),
    ("linked", "ແຫຼ່ງບູຮານວິທະຍາທີ່ເຊື່ອມໂຍງໃນຖານຂໍ້ມູນ MMAP", "Archaeological sites linked in MMAP database"),
    ("Archaeological_Evidence", "ຫຼັກຖານທາງບູຮານວິທະຍາ", "Archaeological evidence"),
    ("interviewer", "ຜູ້ສໍາພາດ", "Interviewers"),
    ("date", "ວັນທີ, ເດືອນ, ປີ ສໍາພາດ", "Interview date"),
]


def load(cur):
    """Every story, with its village, its people and its village's sites."""
    cur.execute('SELECT s.*, v."Village_Name" AS village_en, v."Village_Name_Lo" AS village_lo, '
                'v."District" AS district, v."Province" AS province '
                'FROM "tblStories" s LEFT JOIN "tblVillage" v ON v."Location_ID" = s."Village_ID" '
                'ORDER BY lower(v."Village_Name"), s."Story_ID"')
    stories = cur.fetchall()
    for story in stories:
        story["people"] = db.get_people(cur, story["Story_ID"])
        # not the rows that still wait to be sorted out as repeats or mistakes
        cur.execute('SELECT "Site_Name" AS name, "Site_Short" AS short FROM "tblSite" '
                    'WHERE "Village_ID" = %s AND coalesce("Load_Status", \'\') NOT IN (\'duplicate\', \'invalid\') '
                    'ORDER BY lower("Site_Name"), "Record_No"', (story["Village_ID"],))
        story["sites"] = cur.fetchall()
    return stories


def file_names(stories):
    """The Lao village name of each story, made safe for a file and unlike the others."""
    used, names = set(), []
    for story in stories:
        wanted = story.get("village_lo") or story.get("village_en") or f"story {story['Story_ID']}"
        base = re.sub(r'[\x00-\x1f/\\:*?"<>|]+', " ", unicodedata.normalize("NFC", wanted))
        base = base.strip(" .-") or f"story {story['Story_ID']}"
        name, n = base, 1
        while name.casefold() in used:
            n += 1
            name = f"{base} {n}"
        used.add(name.casefold())
        names.append(name + ".docx")
    return names


def _person(person, lang):
    def part(name):
        return (person.get(f"{name}_{lang}") or "").strip()

    words = [" ".join(filter(None, [part("Honorific"), part("Name")])) or "—"]
    age, job, people = person.get("Age"), part("Occupation"), part("Ethnicity")
    if lang == "Lo":
        words += [f"ອາຍຸ {age} ປີ"] if age else []
        words += [f"ອາຊີບ: {job}"] if job else []
        words += [f"ຊົນເຜົ່າ: {people}"] if people else []
    else:
        words += [f"age {age}"] if age else []
        words += [f"occupation: {job}"] if job else []
        words += [f"ethnicity: {people}"] if people else []
    return ", ".join(words)


def _date(value, lang):
    if not value:
        return ""
    try:
        day = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
    except ValueError:
        return str(value)
    month = LAO_MONTHS[day.month - 1] if lang == "Lo" else day.strftime("%B")
    return f"{day.day} {month} {day.year}"


def _under(story, what, lang):
    """The paragraphs of one section."""
    if what in db.ROLES:
        return [_person(p, lang) for p in story["people"] if what in p["roles"]]
    if what == "date":
        return [_date(story.get("Interview_Date"), lang)]
    if what == "linked":
        found = [s["name"] + (f" ({s['short']})" if s["short"] else "") for s in story["sites"]]
        return found or ["ບໍ່ມີຂໍ້ມູນ" if lang == "Lo" else "None recorded"]
    text = (story.get(f"{what}_{lang}") or "").replace("\r\n", "\n")
    return [line.strip() for line in text.split("\n") if line.strip()]


def _style(style, size, bold=False):
    font = style.font
    font.size, font.bold = Pt(size), bold
    font.color.rgb = RGBColor(0, 0, 0)
    rpr = style.element.get_or_add_rPr()
    fonts = rpr.get_or_add_rFonts()
    fonts.attrib.clear()                    # the template's theme fonts would win
    for slot, name in (("ascii", LATIN_FONT), ("hAnsi", LATIN_FONT), ("eastAsia", LAO_FONT), ("cs", LAO_FONT)):
        fonts.set(qn(f"w:{slot}"), name)
    # Lao is "complex script" to Word, which has its own size and weight
    for tag, value in (("w:szCs", str(size * 2)), ("w:bCs", "1" if bold else "0")):
        element = rpr.find(qn(tag))
        if element is None:
            element = rpr.makeelement(qn(tag), {})
            rpr.append(element)
        element.set(qn("w:val"), value)


def _clean(text):
    """Without the control characters a Word file cannot hold."""
    return re.sub(r"[\x00-\x08\x0b-\x1f\ufffe\uffff]", "", str(text))


def document(story, today=None):
    """One story as the bytes of a .docx file."""
    doc = docx.Document()
    page = doc.sections[0]
    page.page_width, page.page_height = Inches(8.5), Inches(11)
    page.left_margin = page.right_margin = page.top_margin = page.bottom_margin = Inches(1)
    _style(doc.styles["Normal"], 11)
    _style(doc.styles["Heading 1"], 16, True)
    _style(doc.styles["Heading 2"], 11, True)

    def say(text, style=None):
        return doc.add_paragraph(_clean(text), style=style)

    village = [story.get("village_lo"), story.get("village_en")]
    doc.add_heading(_clean(" · ".join(filter(None, village)) or f"Story {story['Story_ID']}"), level=1)
    place = ", ".join(filter(None, [story.get("district"), story.get("province")]))
    if place:
        say(place)
    for title in (story.get("Title_Lo"), story.get("Title_En")):
        if (title or "").strip():
            say(title)
    say("Reviewed: " + ("yes" if story.get("Reviewed") else "no"))
    say(f"Exported from the MMAP database on {today or datetime.now(LAOS_TIME).date().isoformat()}")
    if (story.get("Translation_Note") or "").strip():
        say(f"Translation note: {story['Translation_Note']}")

    for lang in ("Lo", "En"):
        if lang == "En":
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        for number, (what, lao, english) in enumerate(SECTIONS, start=1):
            doc.add_heading(f"{number}. {lao if lang == 'Lo' else english}", level=2)
            for line in _under(story, what, lang) or [""]:
                say(line or "—")

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def put(command, name, content):
    """Send one file; command is the script, with whatever runs it before it."""
    # the name as bytes: under Apache, Python's own encoding may not manage Lao
    run = subprocess.run([*command, name.encode("utf-8")], input=content, capture_output=True, timeout=180)
    if run.returncode:
        said = run.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(said[-400:] or f"the upload script returned {run.returncode}")


class Export:
    """One run at a time, in the background, so that the page can say how far it is."""

    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"running": False, "done": 0, "total": 0, "name": "", "error": "", "finished": ""}

    def status(self):
        with self.lock:
            return dict(self.state)

    def _set(self, **changes):
        with self.lock:
            self.state.update(changes)

    def start(self, creds, command, log):
        """Begin, unless a run is already going."""
        with self.lock:
            if self.state["running"]:
                return False
            self.state = {"running": True, "done": 0, "total": 0, "name": "", "error": "", "finished": ""}
        self.thread = threading.Thread(target=self._run, args=(dict(creds), command, log), daemon=True)
        self.thread.start()
        return True

    def _run(self, creds, command, log):
        try:
            with db.transaction(creds) as cur:  # a connection of its own, read and closed at once
                stories = load(cur)
            self._set(total=len(stories))
            for number, (story, name) in enumerate(zip(stories, file_names(stories))):
                self._set(name=name)
                put(command, name, document(story))
                self._set(done=number + 1)
            self._set(name="", finished=datetime.now(LAOS_TIME).strftime("%Y-%m-%d %H:%M"))
        except Exception as e:                  # whatever it is, the page has to hear of it
            log.exception("story export failed")
            name = self.status()["name"]
            self._set(error=f"{name}: {e}" if name else str(e).strip())
        finally:
            self._set(running=False)
