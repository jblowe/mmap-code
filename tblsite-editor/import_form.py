#!/usr/bin/env python3
"""
import_form.py - write form.json from the SiteForm layout of a QGIS project.

    python import_form.py "PATH/TO/mmap-v2.2.1"

The argument is the project folder (the .qgs file and data.gpkg). Run it again
whenever the form changes.
"""
import csv
import json
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAPPING = HERE.parent / "mmap-solr" / "pipeline" / "tablet_to_postgres_columns.csv"
NULL_CHOICE = re.compile(r"^\{[0-9A-Fa-f-]{36}\}$")   # QGIS's "no value" entry
KINDS = {"CheckBox": "checkbox", "TextEdit": "text", "ValueMap": "select",
         "ValueRelation": "multiselect", "DateTime": "date", "ExternalResource": "photo"}
LABELS = {"Site_Short": "Short ID"}     # where this app's wording differs from QField's


def option(element, name):
    found = element.find(f".//Option[@name='{name}']")
    return None if found is None else found.get("value")


def value_map(widget):
    choices = []
    for entry in widget.find(".//Option[@name='map']").iter("Option"):
        value = entry.get("value")
        if value is not None and not NULL_CHOICE.match(value):
            choices.append([value, entry.get("name")])
    return choices


def lookup(folder, widget):
    table, key, label = (option(widget, n) for n in ("LayerName", "Key", "Value"))
    order = option(widget, "OrderByFieldName") or "rowid"
    if not all(re.fullmatch(r"\w+", x or "") for x in (table, key, label)):
        raise SystemExit(f"unexpected lookup definition: {table}, {key}, {label}")
    if not re.fullmatch(r"\w+", order):
        order = "rowid"
    with sqlite3.connect(f"{(folder / 'data.gpkg').as_uri()}?mode=ro", uri=True) as db:
        return [list(r) for r in db.execute(f'SELECT "{key}", "{label}" FROM "{table}" ORDER BY "{order}"')]


def main(folder):
    folder = Path(folder).resolve()
    project = next(folder.glob("*.qgs"))
    layer = next(x for x in ET.parse(project).getroot().iter("maplayer")
                 if x.findtext("layername") == "SiteForm")
    labels = {a.get("field"): a.get("name") for a in layer.find("aliases")}
    widgets = {f.get("name"): f.find("editWidget") for f in layer.find("fieldConfiguration")}
    with open(MAPPING, newline="", encoding="utf-8-sig") as f:
        columns = {row[1]: row[0] for row in csv.reader(f) if len(row) == 2}

    def field(name):
        if name not in columns:
            raise SystemExit(f"form field '{name}' is not in {MAPPING.name}")
        if columns[name] == "Vill_Name":    # the tablet types a name; here the village is picked
            return {"column": "Village_ID", "label": "Village", "kind": "village"}
        widget = widgets[name]
        kind = KINDS[widget.get("type")]
        item = {"column": columns[name], "label": LABELS.get(columns[name]) or labels.get(name) or name, "kind": kind}
        if kind == "text" and option(widget, "IsMultiline") == "true":
            item["kind"] = "textarea"
        if kind == "select":
            item["choices"] = value_map(widget)
        if kind == "multiselect":
            item["choices"] = lookup(folder, widget)
        return item

    def walk(element):
        items = []
        for child in element:
            if child.tag == "attributeEditorField":
                items.append(field(child.get("name")))
            elif child.tag == "attributeEditorContainer":
                name = child.get("name")
                items.append({"kind": "group", "label": "" if name == "Row" else name,
                              "columns": int(child.get("columnCount") or 1), "items": walk(child)})
        return items

    form = {"source": project.name, "tabs": walk(layer.find("attributeEditorForm"))}
    (HERE / "form.json").write_text(json.dumps(form, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"form.json written from {project.name}: {len(form['tabs'])} tabs")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
