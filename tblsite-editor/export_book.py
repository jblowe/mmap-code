"""All the stories as one Word book: title page, contents, introduction, the
stories in Lao alphabetical order, and an index of proper names.

Each proper name in the text carries a Word index marker (an XE field), and the
index is Word's own: INDEX fields, one for each language and heading. Page
numbers are fields too, filled in once the reader agrees to update them.
"""
import io
import re
import unicodedata

import docx
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

import export_stories as stories_out
import export_text as words

TEXT_WIDTH = Inches(6.5)
# the type of an index marker: one letter for each language and heading
ENTRY_TYPE = {("Lo", "people"): "a", ("Lo", "places"): "b", ("Lo", "other"): "c",
              ("En", "people"): "d", ("En", "places"): "e", ("En", "other"): "f"}
LANGUAGE_ID = {"Lo": 1108, "En": 1033}     # for Word's sorting


# ------------------------------------------------------------------ names

def fold(text, lang):
    """One spelling of a text, for finding names in it."""
    text = unicodedata.normalize("NFKC", str(text or "")).replace("\u200b", "")
    if lang == "Lo":
        # a tone typed before the vowel above it, and spaces, make no difference
        text = re.sub("([\u0ec8-\u0ecb])\u0ecd", "\u0ecd\\1", text)
        return re.sub(r"\s+", "", text)
    return re.sub(r"\s+", " ", text).casefold()


# Names are found afresh at each export, in the database and in the stories
# themselves. What follows are ordinary words that stand next to a name.
CAPITALISED = r"[A-Z][\w'’-]*(?: (?:[A-Z][\w'’-]*|\d+))*"
EN_RULES = [
    ("people", rf"\b(?:Mr|Mrs|Ms|Mister|King|Prince|Thao|Phraya|Auntie|Uncle|Grandfather)\.? +({CAPITALISED})"),
    ("places", rf"\b((?:Ban|Tham|Pha|Phou|Vat|Wat|That|Huay|Houay|Nam|Muang|Mueang|Khua|Hai Hin|Sop|Pak) {CAPITALISED})"),
    ("places", rf"\b({CAPITALISED} (?:[Rr]iver|[Ss]tream|[Cc]reek|[Dd]istrict|[Pp]rovince|[Tt]emple|[Dd]am))\b"),
    ("other", r"\b([A-Z]{3,})\b"),
    ("other", rf"\b({CAPITALISED} (?:Department|Office|Company|Project))\b"),
]
# capitalised words that are not names
NOT_NAMES = set("""a an and are as at before after but by during for from he her his however if in into is it its
    later near no not of on one or she so some the their then there these they this those to today two was we were
    when where which while with according also currently formerly today january february march april may june july
    august september october november december monday tuesday wednesday thursday friday saturday sunday
    note mr mrs ms king prince village cave district province river stream temple""".split())

LAO_WORD = "[\u0e81-\u0edf]"
LAO_PLACE = "ເມືອງ|ແຂວງ|ຫ້ວຍ"
LAO_TITLE = "ທ່ານ|ທ້າວ|ນາງ"
# where one of these words starts, the name before it has ended
LAO_STOP = ("ນີ້|ນັ້ນ|ແຫ່ງ|ດັ່ງ|ຢູ່|ເປັນ|ແມ່ນ|ຕັ້ງ|ໄດ້|ແລະ|ຫຼື|ຊຶ່ງ|ເຊິ່ງ|ທີ່|ມີ|ຈະ|ຈຶ່ງ|ຈິ່ງ|ໄປ|ມາ|ກໍ|ຂອງ|ເພື່ອ|"
            "ໃນ|ວ່າ|ທັງ|ແທນ|ເນື່ອງ|ເມື່ອ|ແລ້ວ|ສະຫງົບ|ຮູ້|ລົງ|ເຄີຍ|ບ່ອນ|ເຂົ້າ|ໄຫຼ|ນໍ້າ|ເບື້ອງ|ແຄມ|ເກົ່າ|ໃຫມ່|ນ້ອຍ|ໃຫຍ່|ຕ່າງ|ອື່ນ|ດຽວ|ເມືອງ|ແຂວງ|ບ້ານ")
SITE_LISTS = ("Archaeological_Sites", "Surveyed_Sites")


def _listed_sites(story, lang):
    """The short "- name" lines of the two site lists."""
    for field_name in SITE_LISTS:
        for line in str(story.get(f"{field_name}_{lang}") or "").splitlines():
            line = line.strip()
            if line.startswith("-"):
                name = re.split(r"[(/:,]", line.lstrip("- "))[0].strip(" .?")
                if 2 < len(name) <= 30:
                    yield name


def _english(text):
    """(heading, name) for what looks like a name in English text."""
    for line in str(text or "").splitlines():
        line = re.sub(r"\b(Mr|Mrs|Ms|No)\.", r"\1", line)
        taken = []
        for category, rule in EN_RULES:
            for match in re.finditer(rule, line):
                start, end = match.span(1)
                if any(start < e and s < end for s, e in taken):
                    continue
                words_of = match.group(1).split()
                while words_of and words_of[0].casefold() in NOT_NAMES:
                    words_of.pop(0)
                if words_of and len(" ".join(words_of)) > 2:
                    taken.append((start, end))
                    yield category, " ".join(words_of)


def _lao(text):
    """The same for Lao, which has neither capitals nor spaces between words."""
    text = str(text or "").replace("\u200b", "")
    for match in re.finditer(rf"({LAO_PLACE}) ?({LAO_WORD}+)", text):
        head, rest = match.groups()
        name = re.split(LAO_STOP, rest)[0]
        if 2 <= len(name) <= 14:
            yield "places", head + name
    for match in re.finditer(rf"(?<!{LAO_WORD})(?:{LAO_TITLE}) ?({LAO_WORD}{{2,14}})(?: ({LAO_WORD}{{2,16}}))?", text):
        first, last = match.groups()
        first = re.split(LAO_STOP, first)[0]
        last = last if last and not re.match(LAO_STOP, last) else ""
        if len(first) >= 2:
            yield "people", f"{first} {re.split(LAO_STOP, last)[0]}".strip()


def database_names(cur):
    """Names anywhere in the database that the stories might mention.

    Only those that a story does mention get into the index.
    """
    def rows(query):
        cur.execute(query)
        return cur.fetchall()

    found = {"people": [], "places": [], "other": []}
    for row in rows('SELECT "Village_Name" AS en, "Village_Name_Lo" AS lo, "District" AS district, '
                    '"Province" AS province FROM "tblVillage"'):
        found["places"].append((row["en"] or "", row["lo"] or ""))
        found["places"] += [(row["district"] or "", ""), (row["province"] or "", "")]
    for row in rows('SELECT "Site_Name" AS name FROM "tblSite" '
                    'WHERE coalesce("Load_Status", \'\') NOT IN (\'duplicate\', \'invalid\')'):
        found["places"].append((row["name"] or "", ""))
    for person in rows('SELECT * FROM "tblParticipants"'):
        found["people"].append((person.get("Name_En") or "", person.get("Name_Lo") or "", lao_keys(person)))
        found["other"].append((person.get("Ethnicity_En") or "", person.get("Ethnicity_Lo") or ""))
    return found


def names_in(stories, database=None):
    """{heading: [(English, Lao, ...)]} from the database records and the stories' text."""
    found = {heading: list((database or {}).get(heading, [])) for heading in ("people", "places", "other")}
    for story in stories:
        found["places"].append((story.get("village_en") or "", story.get("village_lo") or ""))
        found["places"] += [(story.get(part) or "", "") for part in ("district", "province")]
        found["places"] += [(site["name"], "") for site in story["sites"]]
        for person in story["people"]:
            found["people"].append((person.get("Name_En") or "", person.get("Name_Lo") or "", lao_keys(person)))
            found["other"].append((person.get("Ethnicity_En") or "", person.get("Ethnicity_Lo") or ""))
    for story in stories:                    # the database first: its spelling is the one printed
        found["places"] += [(name, "") for name in _listed_sites(story, "En")]
        found["places"] += [("", name) for name in _listed_sites(story, "Lo")]
        for key, value in story.items():
            if key.endswith("_En") and key != "Translation_Note":
                for category, name in _english(value):
                    found[category].append((name, ""))
            elif key.endswith("_Lo") and key != "village_lo":
                for category, name in _lao(value):
                    found[category].append(("", name))
    return found


def lao_keys(person):
    """What to look for to find a person in Lao text, if the bare name will not do.

    A one-word given name can also be an ordinary word, and Lao has no spaces
    between words. So it counts only where it
    follows a title, or stands before the age as in the list of informants.
    """
    name = (person.get("Name_Lo") or "").strip()
    if not name or " " in name:
        return None
    titles = ["ທ່ານ", "ທ້າວ", "ນາງ", "ນ.", "ພໍ່", "ແມ່", (person.get("Honorific_Lo") or "").strip()]
    return [title + name for title in titles if title] + [name + ", ອາຍຸ"]


def terms(stories, database=None):
    """{lang: [(category, printed name, [spellings])]} for the index."""
    listed = names_in(stories, database)
    out = {}
    for lang, column in (("En", 0), ("Lo", 1)):
        merged, seen = {}, {}
        for category, pairs in listed.items():
            for pair in pairs:
                spellings = [s.strip() for s in pair[column].split("|") if len(s.strip()) > 1]
                if not spellings:
                    continue
                look_for = lang == "Lo" and len(pair) > 2 and pair[2]
                keys = [fold(s, lang) for s in look_for or spellings]
                # a name already listed under another heading or spelling stays one entry
                at = next((seen[k] for k in keys if k in seen), (category, spellings[0]))
                merged.setdefault(at, set()).update(keys)
                seen.update(dict.fromkeys(keys, at))
        out[lang] = [(category, name, sorted(keys)) for (category, name), keys in merged.items()]
    return out


def found_in(text, known, lang):
    """The entries named in a text. The longest name wins over a shorter one inside it."""
    text = fold(text, lang)
    spellings = sorted(((s, i) for i, (_, _, keys) in enumerate(known) for s in keys),
                       key=lambda pair: -len(pair[0]))
    found = set()
    for spelling, i in spellings:
        if spelling not in text:     # quick: there are far more names than any paragraph has
            continue
        pattern = re.escape(spelling)
        if lang == "En":
            pattern = rf"(?<![a-z0-9]){pattern}(?![a-z0-9])"
        text, n = re.subn(pattern, "\x00", text)
        if n:
            found.add(i)
    return found


# ------------------------------------------------------------------ Word

def _element(tag, **attributes):
    element = OxmlElement(tag)
    for name, value in attributes.items():
        element.set(qn(f"w:{name}"), str(value))
    return element


def _mark(paragraph, kind, **more):
    run = paragraph.add_run()
    run._r.append(_element("w:fldChar", fldCharType=kind, **more))


def _instruction(paragraph, text):
    element = _element("w:instrText")
    element.set(qn("xml:space"), "preserve")
    element.text = f" {text} "
    paragraph.add_run()._r.append(element)


def mark_name(paragraph, name, entry_type):
    """A hidden index marker. A colon would make a subentry, so it is escaped."""
    name = stories_out.clean(name).replace("\\", "").replace('"', "'").replace(":", "\\:")
    _mark(paragraph, "begin")
    _instruction(paragraph, f'XE "{name}" \\f "{entry_type}"')
    _mark(paragraph, "end")


def wrap_field(first, last, instruction):
    """One field round whole paragraphs, which are what it shows until updated."""
    begin, code, separate = (first._p.makeelement(qn("w:r"), {}) for _ in range(3))
    begin.append(_element("w:fldChar", fldCharType="begin"))
    text = _element("w:instrText")
    text.set(qn("xml:space"), "preserve")
    text.text = f" {instruction} "
    code.append(text)
    separate.append(_element("w:fldChar", fldCharType="separate"))
    at = 1 if first._p.pPr is not None else 0
    for offset, run in enumerate((begin, code, separate)):
        first._p.insert(at + offset, run)
    _mark(last, "end")


def field(paragraph, instruction, shown="—"):
    _mark(paragraph, "begin")
    _instruction(paragraph, instruction)
    _mark(paragraph, "separate")
    paragraph.add_run(shown)
    _mark(paragraph, "end")


class Book:
    def __init__(self):
        self.doc = docx.Document()
        stories_out.set_up(self.doc)
        self.bookmarks = 0

    def say(self, text="", style=None, align=None):
        paragraph = self.doc.add_paragraph(stories_out.clean(text), style=style)
        if align is not None:
            paragraph.alignment = align
        return paragraph

    def bookmark(self, paragraph):
        self.bookmarks += 1
        name = f"_mmap{self.bookmarks}"
        paragraph._p.insert(1 if paragraph._p.pPr is not None else 0,
                            _element("w:bookmarkStart", id=self.bookmarks, name=name))
        paragraph._p.append(_element("w:bookmarkEnd", id=self.bookmarks))
        return name

    def page_break(self):
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def section(self, header=None, numbers=None, restart=False, new=True):
        """Begin a section on an odd (right-hand) page, with its own header and numbering."""
        section = self.doc.add_section(WD_SECTION.ODD_PAGE) if new else self.doc.sections[0]
        section.header.is_linked_to_previous = False
        section.footer.is_linked_to_previous = False
        head, foot = section.header.paragraphs[0], section.footer.paragraphs[0]
        head.text, foot.text = "", ""
        if header:                              # Lao at the left, English at the right
            # the template's header style has a middle stop; without clearing it the English stops there
            head.paragraph_format.tab_stops.add_tab_stop(TEXT_WIDTH // 2, WD_TAB_ALIGNMENT.CLEAR)
            head.paragraph_format.tab_stops.add_tab_stop(TEXT_WIDTH, WD_TAB_ALIGNMENT.RIGHT)
            head.add_run(stories_out.clean(f"{header[0]}\t{header[1]}")).font.size = Pt(9)
        properties = section._sectPr
        for old in properties.findall(qn("w:pgNumType")):
            properties.remove(old)
        if numbers:
            foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
            field(foot, "PAGE", "1")
            kind = _element("w:pgNumType", fmt=numbers)
            if restart:
                kind.set(qn("w:start"), "1")
            properties.find(qn("w:pgMar")).addnext(kind)
        return section

    def leader(self, text, refs, style=None):
        """A line of the contents or the index: text, dots, page numbers."""
        paragraph = self.say(text, style=style)
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.line_spacing = 1.0
        paragraph.paragraph_format.tab_stops.add_tab_stop(TEXT_WIDTH, WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        paragraph.add_run("\t")
        for i, ref in enumerate(refs):
            if i:
                paragraph.add_run(", ")
            field(paragraph, f"PAGEREF {ref} \\h")
        return paragraph

    def ask_to_update(self):
        settings = self.doc.settings.element
        element = _element("w:updateFields", val="true")
        for tag in ("w:hdrShapeDefaults", "w:footnotePr", "w:endnotePr", "w:compat"):
            after = settings.find(qn(tag))
            if after is not None:
                after.addprevious(element)
                return
        settings.append(element)


def book(stories, order, today=None, database=None):
    """The whole book as the bytes of a .docx file.

    stories are already in Lao order; order(list) puts Lao words in that order.
    """
    out = Book()
    say, heading = out.say, out.doc.add_heading
    centre = WD_ALIGN_PARAGRAPH.CENTER

    # the title page: no header, no number
    out.section(new=False)
    for _ in range(6):
        say()
    for text, size in ((words.TITLE_LO, 24), (words.TITLE_EN, 24), ("", 12),
                       (words.PROJECT_LO, 14), (words.PROJECT_EN, 14)):
        run = say(align=centre).add_run(text)
        run.font.size = Pt(size)
        run._r.get_or_add_rPr().append(_element("w:szCs", val=size * 2))

    titles = (words.TITLE_LO, words.TITLE_EN)
    out.section(header=titles, numbers="lowerRoman", restart=True)
    contents = say(f"{words.CONTENTS[0]} · {words.CONTENTS[1]}")
    contents.runs[0].bold, contents.runs[0].font.size = True, Pt(16)
    at_contents = len(out.doc.paragraphs)

    out.page_break()
    introduction = []
    for lang, i, text in (("Lo", 0, words.INTRODUCTION_TEXT_LO), ("En", 1, words.INTRODUCTION_TEXT_EN)):
        if lang == "En":
            out.page_break()
        introduction.append((words.INTRODUCTION[i], out.bookmark(heading(words.INTRODUCTION[i], level=1))))
        for line in text:
            say(line)

    known = terms(stories, database)
    pages = {"Lo": {}, "En": {}}                # lang: {entry number: [bookmarks]}
    entries = list(introduction)
    for number, story in enumerate(stories):
        village = (story.get("village_lo") or "", story.get("village_en") or "")
        out.section(header=village, numbers="decimal", restart=number == 0)
        title = stories_out.heading_of(story)
        head = heading(title, level=1)
        mark = out.bookmark(head)
        entries.append((title, mark))
        stories_out.about(say, story, today)
        for lang in ("Lo", "En"):
            # the village in the story's title counts as named where the story begins
            titled = found_in(title, known[lang], lang)
            for i in titled:
                pages[lang].setdefault(i, []).append(mark)
                category, name, _ = known[lang][i]
                mark_name(head, name, ENTRY_TYPE[lang, category])
            seen = set(titled) if lang == "Lo" else set()
            start = len(out.doc.paragraphs)
            stories_out.half(out.doc, say, story, lang)
            for paragraph in out.doc.paragraphs[start:]:
                named = found_in(paragraph.text, known[lang], lang)
                for i in sorted(named):          # every place it is named, for Word's index
                    category, name, _ = known[lang][i]
                    mark_name(paragraph, name, ENTRY_TYPE[lang, category])
                new = named - seen
                if new:
                    ref = out.bookmark(paragraph)
                    for i in new:
                        pages[lang].setdefault(i, []).append(ref)
                    seen |= new

    # the index
    out.section(header=words.INDEX, numbers="decimal")
    for lang, column in (("Lo", 0), ("En", 1)):
        if lang == "En":
            out.page_break()
        entries.append((words.INDEX[column], out.bookmark(heading(words.INDEX[column], level=1))))
        for category, titles_of in (("people", words.PEOPLE_HEADING), ("places", words.PLACES_HEADING),
                                    ("other", words.OTHER_HEADING)):
            named = {known[lang][i][1]: refs for i, refs in pages[lang].items() if known[lang][i][0] == category}
            if not named:
                continue
            heading(titles_of[column], level=2)
            sorted_names = order(list(named)) if lang == "Lo" else sorted(named, key=str.casefold)
            listing = [out.leader(name, named[name]) for name in sorted_names]
            wrap_field(listing[0], listing[-1],
                       f'INDEX \\f "{ENTRY_TYPE[lang, category]}" \\e "\t" \\z "{LANGUAGE_ID[lang]}"')

    # the contents, now that everything it lists has its bookmark
    after = out.doc.paragraphs[at_contents - 1]._p
    lines = []
    for text, mark in entries:
        paragraph = out.leader(text, [mark])
        lines.append(paragraph)
        after.addnext(paragraph._p)
        after = paragraph._p
    wrap_field(lines[0], lines[-1], 'TOC \\o "1-1" \\h')

    out.ask_to_update()
    saved = io.BytesIO()
    out.doc.save(saved)
    return saved.getvalue()
