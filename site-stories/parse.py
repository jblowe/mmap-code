"""Turn a story .docx into a plain dict. No database access here."""
import hashlib
import re
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from datetime import date

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
# The sections that are stored.
SECTIONS = ("history_settlement", "archaeological_sites", "surveyed_sites", "archaeological_evidence")
# Sections of the 2025 form that are no longer stored. A document with text under one of
# them is refused, so that the text gets moved; the bare heading is fine.
REMOVED = {"history_modifications": "Modifications over time", "chance_finds": "Chance finds",
           "observations": "Observations"}

QUOTES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
                        "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"'})


def norm(s):
    """For matching only: Lao documents mix composed and decomposed vowel signs."""
    return unicodedata.normalize("NFKC", s).replace("\u200b", "")


# Heading of each section: (start of line, end of the printed question)
HEADINGS = {
    "lo": [
        ("informants", r"(ຜູ້ໃຫ້ຂໍ້ມູນ|ຊື່ ແລະ ນາມສະກຸນ ຜູ້ໃຫ້)", None),
        ("history_settlement", r"ຄວາມເປັນມາຂອງການຕັ້ງຖິ່ນຖານ", r"ອ້ອມຮອບ"),
        ("history_modifications", r"ການປ່ຽນແປງຂອງພື້ນທີ່", r"ອື່ນໆ\s*\)"),
        ("chance_finds", r"ການຄົ້ນພົບວັດຖຸບູຮານຂອງ", r"ພາບຖ່າຍ\.?"),
        ("observations", r"ເຈົ້າຂອງພື້ນທີ່ ແລະ", r"ຊື່ບ້ານ\s*\)\.?"),
        ("surveyed_sites", r"ແຫຼ່ງບູຮານ(ວິທະຍາ)?ທີ່(ໄດ້)?ທໍາການສໍາຫຼວດ", None),
        ("archaeological_sites", r"ແຫຼ່ງບູຮານວິທະຍາ\s*(:|$)", None),
        ("archaeological_evidence", r"ຫຼັກຖານທາງບູຮານວິທະຍາ\s*(:|$)", None),
        ("interviewers", r"ຜູ້ສໍາພາດ", None),
        ("date", r"ວັນທີ, ເດືອນ", None),
    ],
    "en": [
        ("informants", r"Names?, ages", None),
        ("history_settlement", r"History of settlement", r"surrounding area\s*\.?"),
        ("history_modifications", r"History of modifications", r"of\s+site\s*\.?"),
        ("chance_finds", r"Chance finds by", r"photographs\s*\.?"),
        ("observations", r"Observations of owners", r"name of village\s*\)?\.?"),
        ("interviewers", r"Interviewers?\s*:", None),
        ("date", r"(Interview date|Date of interview)", None),
    ],
}

LO_MONTHS = ["ມັງກອນ", "ກຸມພາ", "ມີນາ", "ເມສາ", "ພຶດສະພາ", "ມິຖຸນາ",
             "ກໍລະກົດ", "ສິງຫາ", "ກັນຍາ", "ຕຸລາ", "ພະຈິກ", "ທັນວາ"]
EN_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def _para_text(p):
    out = []
    for e in p.iter():
        if e.tag == W + "t":
            out.append(e.text or "")
        elif e.tag == W + "tab":
            out.append(" ")
        elif e.tag in (W + "br", W + "cr"):
            out.append("\n")
    return "".join(out)


def read_docx(path):
    """Return (lines, comments). Tracked changes are read as if accepted."""
    with zipfile.ZipFile(path) as z:
        body = ET.fromstring(z.read("word/document.xml")).find(W + "body")
        lines = []
        for p in body.iter(W + "p"):
            lines.extend(_para_text(p).split("\n"))
        comments = []
        if "word/comments.xml" in z.namelist():
            for c in ET.fromstring(z.read("word/comments.xml")).iter(W + "comment"):
                t = " ".join(_para_text(p) for p in c.iter(W + "p")).strip()
                if t:
                    comments.append(t.translate(QUOTES))
    lines = [ln.translate(QUOTES).strip() for ln in lines]
    lines = [ln for ln in lines if ln and not re.fullmatch(r"[.\u2026\s_-]+", ln)]
    return lines, comments


def parse_date(s):
    s = norm(s)
    for i, m in enumerate(LO_MONTHS, 1):
        hit = re.search(r"(\d{1,2})\s*" + norm(m) + r"\s*(\d{4})", s)
        if hit:
            return date(int(hit[2]), i, int(hit[1]))
    for pat, d, m, y in ((r"(\d{1,2})\s+([A-Za-z]{3,})\.?,?\s+(\d{4})", 1, 2, 3),
                         (r"([A-Za-z]{3,})\.?\s+(\d{1,2}),?\s+(\d{4})", 2, 1, 3)):
        hit = re.search(pat, s)
        if hit and hit[m][:3].lower() in EN_MONTHS:
            return date(int(hit[y]), EN_MONTHS.index(hit[m][:3].lower()) + 1, int(hit[d]))
    return None


def _heading(line, lang):
    """Return (section, text following the printed question) or None."""
    bare = re.sub(r"^\d[\s\u200b]*[.)][\s\u200b]*", "", line)
    nbare = norm(bare)
    for name, start, end in HEADINGS[lang]:
        hit = re.match(norm(start), nbare, re.I)
        if not hit:
            continue
        if end is None:  # short field: the answer is after the first colon
            return name, bare.split(":", 1)[1].strip() if ":" in bare else ""
        # Cut the original line after the shortest prefix that contains the end of the question
        for i in range(1, len(bare) + 1):
            if re.search(norm(end), norm(bare[:i]), re.I):
                return name, bare[i:].lstrip(" .)")
        return name, ""
    return None


def split_sections(lines, lang):
    sections, preamble, current = {}, [], None
    for line in lines:
        h = _heading(line, lang)
        if h:
            current, rest = h
            sections[current] = [rest] if rest else []
        elif current is None:
            preamble.append(line)
        else:
            sections[current].append(line)
    return preamble, sections


def _text(lines):
    return "\n".join(lines).strip() or None


HONORIFICS = {
    "lo": r"(ທ່ານ\s+ນາງ|ທ່ານ\s+ນ\.|ນ\.|ທ່ານ|ນາງ|ທ້າວ|ແມ່ເຖົ້າ|ພໍ່ເຖົ້າ)\s*",
    "en": r"(Mrs|Mr|Ms|Miss|Dr)\b\.?\s*",
}


def parse_informant(line, lang):
    line = re.sub(r"^\d\s*[.)]\s*", "", line.strip())
    p = dict.fromkeys(("honorific", "name", "occupation", "ethnicity", "village"))
    p["age"] = p["remark"] = None
    hit = re.match(HONORIFICS[lang], line)
    if hit:
        p["honorific"], line = hit[1], line[hit.end():]
    if lang == "lo":
        age = re.search(r"(?:ອາຍຸ\s*:?\s*)?(\d{1,3})\s*ປີ", line)
        eth = re.search(r"ຊົນເຜົ່າ\s*:\s*(.+)$", line)
    else:
        age = re.search(r"(?:Age\s*:?\s*)?(\d{1,3})(\s*years?\s*old)?", line, re.I)
        eth = re.search(r"Ethnicity\s*:\s*(.+)$", line, re.I)
    rest = ""
    if age:
        name_end = age.start()
    else:  # age left blank ("ອາຍຸ ... ປີ") or not given
        head = line[:eth.start()] if eth else line
        head = re.sub(r"ອາຍຸ\s*:?[\s.\u2026]*ປີ", "", head)
        name, _, rest = head.partition(",")
        line_name, name_end = name, None
    p["name"] = (line[:name_end] if age else line_name).strip(" ,.:") or None
    if eth:
        # anything after the first sentence is a remark, not part of the ethnicity
        value, *tail = re.split(r"\.\s+", eth[1], maxsplit=1)
        p["ethnicity"] = value.strip(" ,.") or None
        p["remark"] = tail[0].strip() if tail else None
    if age:
        p["age"] = int(age[1])
        rest = line[age.end(): eth.start() if eth else len(line)]
    if rest:
        jobs = []
        for part in re.split(r"[,;]|\.\s|\.$", rest):
            part = part.strip(" .")
            village = re.match(r"ບ້ານ\s*:\s*(.+)", part)
            if village:
                p["village"] = village[1].strip()
            elif part:
                jobs.append(re.sub(r"^(Occupation|ອາຊີບ)\s*:\s*", "", part))
        p["occupation"] = ", ".join(jobs) or None
    return p


def split_names(s, lang):
    seps = r"\s*(?:,|&|\band\b)\s*" if lang == "en" else r"\s*(?:,|ແລະ)\s*"
    return [n.strip(" .") for n in re.split(seps, s) if n.strip(" .")]


def _has_words(text):
    """More than dots and dashes."""
    return bool(text and re.search(r"[^\W_]", text))


def removed_sections(parsed):
    """[(language, section name)] for every removed section the document has text under."""
    return [(language, label) for lang, language in (("lo", "Lao"), ("en", "English"))
            for name, label in REMOVED.items()
            if _has_words(((parsed[lang] or {}).get("removed") or {}).get(name))]


def _numbered(sections, lang):
    out = {k: _text(sections.get(k, [])) for k in SECTIONS}
    out["removed"] = {k: _text(sections.get(k, [])) for k in REMOVED}
    out["informants"] = [parse_informant(ln, lang) for ln in sections.get("informants", [])
                         if re.search(r"\d", ln)
                         or re.match(HONORIFICS[lang], re.sub(r"^\d\s*[.)]\s*", "", ln))]
    out["interviewers"] = split_names(" , ".join(sections.get("interviewers", [])), lang)
    date_lines = sections.get("date", [])
    out["date_text"] = date_lines[0] if date_lines else ""
    out["date"] = parse_date(out["date_text"])
    out["extra"] = date_lines[1:]  # e.g. a trailing NOTE:
    return out


def _narrative(lines, lang):
    """A folktale: header, date, numbered informants, title, free text."""
    start = r"(ວັນທີ|Date)\s*:"
    idx = next((i for i, ln in enumerate(lines) if re.match(norm(start), norm(ln), re.I)), None)
    if idx is None:
        return None
    out = dict.fromkeys(SECTIONS)
    out.update(date_text=lines[idx], date=parse_date(lines[idx]), interviewers=[], extra=[])
    i = idx + 1
    informants = []
    while i < len(lines) and re.match(r"\d\s*[.)]", lines[i]):
        informants.append(parse_informant(lines[i], lang))
        i += 1
    out["informants"] = informants
    out["title"] = lines[i] if i < len(lines) else None
    out["removed"] = {"observations": _text(lines[i + 1:])}   # a folktale has no other place
    out["preamble"] = lines[:idx]
    return out


def parse_story(path):
    """Return the parsed story, or None if the document holds no interview."""
    lines, comments = read_docx(path)
    en_start = next((i for i, ln in enumerate(lines)
                     if re.match(r"(\d\s*[.)]\s*)?(Names?, ages|Informant Villagers)", ln, re.I)), None)
    has_lao_block = any((h := _heading(ln, "lo")) and h[0] == "informants" for ln in lines)

    if has_lao_block or (en_start is not None and _heading(lines[en_start], "en")):
        kind = "interview"
        # Everything from the end of the Lao date line to the English informants is the English title
        lo_end = en_start if en_start is not None else len(lines)
        date_i = next((i for i, ln in enumerate(lines[:lo_end])
                       if (h := _heading(ln, "lo")) and h[0] == "date"), None)
        cut = date_i + 1 if date_i is not None else lo_end
        lo_lines, en_title, en_lines = lines[:cut], lines[cut:lo_end], lines[lo_end:]
        lo_pre, lo_sec = split_sections(lo_lines, "lo")
        lo = _numbered(lo_sec, "lo") if lo_sec else None
        _, en_sec = split_sections(en_lines, "en")
        en = _numbered(en_sec, "en") if en_sec else None
        if lo:
            lo["title"] = _text(lo_pre)
        if en:
            en["title"] = _text(en_title)
    elif en_start is not None:
        kind = "narrative"
        lo = _narrative(lines[:en_start], "lo")
        en = _narrative(lines[en_start:], "en")
        if en:
            en["preamble"] = []
    else:
        return None

    header = " ".join(lines[:6])
    return {
        "kind": kind, "lo": lo, "en": en, "comments": comments, "header": header,
        "text_hash": hashlib.sha256("\n".join(lines + comments).encode()).hexdigest()[:16],
    }
