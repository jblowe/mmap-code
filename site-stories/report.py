"""The Word document describing Lao / English differences and other issues."""
from datetime import date

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt


def _bullets(doc, items):
    for item in items:
        doc.add_paragraph(item, style="List Bullet")


def write_report(path, stories, added, skipped, warnings):
    doc = Document()
    style = doc.styles["Normal"]
    style.font.size = Pt(10.5)
    style.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:cs"), "Lao Sangam MN")

    doc.add_heading("Site stories: Lao and English differences", 0)
    doc.add_paragraph(
        f"Generated {date.today():%d %B %Y} from {len(stories)} stories. Both language versions are "
        "stored in the database exactly as written (apart from straightened quotes). This file is "
        "overwritten on every import.")
    doc.add_paragraph(
        "Differences in meaning come from a human-reviewed list made in one reading pass; they are "
        "not a line-by-line translation check. 'Automatic checks' are recomputed on every import.")

    waiting = [s for s in stories if s["review_status"] != "reviewed"]
    if waiting:
        doc.add_heading("Stories that need review", 1)
        _bullets(doc, [f"{s['key']}: {s['review_status']}" for s in waiting])

    doc.add_heading("By story", 1)
    for s in stories:
        doc.add_heading(f"{s['key']} ({s['village']['name_en'] or 'village unknown'}, "
                        f"{s['interview_date'] or 'no date'})", 2)
        doc.add_paragraph(f"File: {s['source_file']}")
        if not (s["differences"] or s["checks"] or s["remarks"]):
            doc.add_paragraph("No differences noted.")
        if s["differences"]:
            doc.add_paragraph("Lao / English differences:")
            _bullets(doc, s["differences"])
        if s["checks"]:
            doc.add_paragraph("Automatic checks:")
            _bullets(doc, s["checks"])
        if s["remarks"]:
            doc.add_paragraph("Other remarks:")
            _bullets(doc, s["remarks"])

    doc.add_heading("Villages added to tblVillage by this import", 1)
    if added:
        table = doc.add_table(rows=1, cols=3, style="Light Grid Accent 1")
        for cell, text in zip(table.rows[0].cells, ("Location_ID", "Village_Name", "Comments")):
            cell.text = text
        for row in added:
            for cell, value in zip(table.add_row().cells, row):
                cell.text = str(value or "")
    else:
        doc.add_paragraph("None.")

    if warnings:
        doc.add_heading("Import warnings", 1)
        _bullets(doc, warnings)
    doc.add_heading("Documents not treated as stories", 1)
    _bullets(doc, skipped)
    doc.save(path)
