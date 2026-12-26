"""The "story" links of the Site Catalog and the window they open."""
import html
from datetime import date

# Field labels as printed in the story documents, without their numbers.
LABELS = {
    "Lo": {
        "informants": "ຜູ້ໃຫ້ຂໍ້ມູນ",
        "History_Settlement": "ຄວາມເປັນມາຂອງການຕັ້ງຖິ່ນຖານ, ຄວາມເປັນເຈົ້າຂອງພື້ນທີ່, ການນໍາໃຊ້ພື້ນທີ່ ແລະ ຂອບເຂດອ້ອມຮອບ",
        "History_Modifications": "ການປ່ຽນແປງຂອງພື້ນທີ່ (ເປັນຕົ້ນແມ່ນ ການກໍ່ສ້າງ, ການເຮັດສວນຜັກ, ການຂຸດໜອງປາ, ຂຸດນໍ້າສ້າງ, ການຖົມດິນ, ການຂຸດຄອງນໍ້າ ແລະ ອື່ນໆ)",
        "Chance_Finds": "ການຄົ້ນພົບວັດຖຸບູຮານຂອງເຈົ້າຂອງພື້ນທີ່ທີ່ເປັນແຫຼ່ງບູຮານວິທະຍາ ລວມທັງພາບຖ່າຍ",
        "Observations": "ເຈົ້າຂອງພື້ນທີ່ ແລະ ຜູ້ຢູ່ອາໄສໃກ້ຄຽງ ເຄີຍໄດ້ເຫັນກິດຈະກໍາຕ່າງໆທີ່ເກີດຂຶ້ນພາຍໃນພື້ນທີ່ ຫຼື ພື້ນທີ່ໃກ້ຄຽງ",
        "Archaeological_Sites": "ແຫຼ່ງບູຮານວິທະຍາ",
        "Surveyed_Sites": "ແຫຼ່ງບູຮານວິທະຍາທີ່ໄດ້ທໍາການສໍາຫຼວດ",
        "Archaeological_Evidence": "ຫຼັກຖານທາງບູຮານວິທະຍາ",
        "interviewers": "ຜູ້ສໍາພາດ",
        "date": "ວັນທີ, ເດືອນ, ປີ ສໍາພາດ",
        "age": "ອາຍຸ {} ປີ", "occupation": "ອາຊີບ: {}", "ethnicity": "ຊົນເຜົ່າ: {}",
    },
    "En": {
        "informants": "Names, ages, occupations of informants",
        "History_Settlement": "History of settlement, ownership, and uses of site and surrounding area",
        "History_Modifications": "History of modifications (building, gardening, digging pond building etc.) of site",
        "Chance_Finds": "Chance finds by owners/residents of the site, including photographs",
        "Observations": "Observations of owners and nearby residents of activities on and near the site",
        "Archaeological_Sites": "Archaeological sites",
        "Surveyed_Sites": "Archaeological sites surveyed",
        "Archaeological_Evidence": "Archaeological evidence",
        "interviewers": "Interviewer",
        "date": "Interview date",
        "age": "Age: {}", "occupation": "Occupation: {}", "ethnicity": "Ethnicity: {}",
    },
}
# The two forms of story document; a story is shown with the fields of its own.
SECTIONS = ("History_Settlement", "History_Modifications", "Chance_Finds", "Observations")
VILLAGE_SECTIONS = ("History_Settlement", "Archaeological_Sites", "Surveyed_Sites",
                    "Archaeological_Evidence")

LO_MONTHS = ["ມັງກອນ", "ກຸມພາ", "ມີນາ", "ເມສາ", "ພຶດສະພາ", "ມິຖຸນາ",
             "ກໍລະກົດ", "ສິງຫາ", "ກັນຍາ", "ຕຸລາ", "ພະຈິກ", "ທັນວາ"]
EN_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def esc(value):
    return html.escape(str(value or ""), quote=True)


def format_date(iso, lang):
    if not iso:
        return ""
    d = date.fromisoformat(iso)
    month = (LO_MONTHS if lang == "Lo" else EN_MONTHS)[d.month - 1]
    return f"{d.day:02d} {month} {d.year}"


def informant_line(person, lang):
    labels = LABELS[lang]
    honorific = person.get(f"Honorific_{lang}")
    if honorific and lang == "En":
        honorific += "."
    name = " ".join(x for x in (honorific, person.get(f"Name_{lang}")) if x)
    parts = [name]
    if person.get("Age"):
        parts.append(labels["age"].format(person["Age"]))
    if person.get(f"Occupation_{lang}"):
        parts.append(labels["occupation"].format(person[f"Occupation_{lang}"]))
    if person.get(f"Ethnicity_{lang}"):
        parts.append(labels["ethnicity"].format(person[f"Ethnicity_{lang}"]))
    return ", ".join(p for p in parts if p)


def render_language(story, lang):
    labels = LABELS[lang]
    values = [("informants", "\n".join(informant_line(p, lang) for p in story["informants"]))]
    village = any(story.get(f"{name}_{x}") for name in VILLAGE_SECTIONS[1:] for x in ("En", "Lo"))
    values += [(name, story.get(f"{name}_{lang}"))
               for name in (VILLAGE_SECTIONS if village else SECTIONS)]
    values += [
        ("interviewers", ", ".join(p.get(f"Name_{lang}") or p.get("Name_En") or ""
                                   for p in story["interviewers"])),
        ("date", format_date(story["interview_date"], lang)),
    ]
    out = [f'<section lang="{lang.lower()}">']
    if story.get(f"Title_{lang}"):
        out.append(f'<h2>{esc(story[f"Title_{lang}"])}</h2>')
    if lang == "En" and story.get("Translation_Note"):
        out.append(f'<p class="note">{esc(story["Translation_Note"])}</p>')
    for key, value in values:
        out.append(f'<h3>{esc(labels[key])}</h3><p>{esc(value) or "&mdash;"}</p>')
    out.append("</section>")
    return "".join(out)


def story_link(record_no, text):
    return (f'<a href="#" class="story-link" onclick="showStory(\'{esc(record_no)}\'); return false;">'
            f'{esc(text)}</a>')


def render_template(record_no, site_name, stories):
    """The content of one site's story window, held unrendered in the catalog."""
    body = "".join(render_language(s, "Lo") + render_language(s, "En") for s in stories)
    return (f'<template id="story-{esc(record_no)}" data-title="{esc(site_name)}: story">'
            f'<h1>{esc(site_name)}</h1>{body}</template>')


STORY_SCRIPT = """
<script>
function showStory(id){
  const t = document.getElementById("story-" + id);
  const w = window.open("about:blank", "_blank");
  if(!t || !w){ return; }
  try { w.opener = null; } catch(e) {}
  const d = w.document;
  d.open();
  d.write("<!DOCTYPE html><html><head><meta charset='utf-8'>"
    + "<meta name='viewport' content='width=device-width, initial-scale=1'><style>"
    + "body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,'Noto Sans Lao','Lao Sangam MN',sans-serif;"
    + "max-width:760px;margin:0 auto;padding:16px;line-height:1.6;}"
    + "h1{font-size:20px;}h2{font-size:17px;margin:24px 0 8px;}"
    + "h3{font-size:14px;margin:16px 0 4px;border-bottom:1px solid #ddd;}"
    + "p{font-size:14px;margin:0;white-space:pre-wrap;}"
    + "p.note{font-style:italic;color:#666;}"
    + "section + section{border-top:2px solid #999;margin-top:28px;}"
    + "</style></head><body></body></html>");
  d.close();
  d.title = t.dataset.title;
  d.body.innerHTML = t.innerHTML;
}
</script>
"""
