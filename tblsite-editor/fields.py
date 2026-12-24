"""Converting between tblSite values and form strings. No database access here."""
from __future__ import annotations

import csv
import math
import re
from datetime import date

NUMBER_TYPES = {"real", "double precision", "numeric", "integer", "smallint", "bigint"}
INTEGER_TYPES = {"integer", "smallint", "bigint"}


def walk(items):
    """Every field in the form, in order."""
    for item in items:
        if item["kind"] == "group":
            yield from walk(item["items"])
        else:
            yield item


def is_ticked(value):
    """tblSite stores a ticked box as -1."""
    return value not in (None, False, 0, "", "0")


def number_text(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def to_form(field, value):
    """The string the form shows for a database value."""
    if field["kind"] == "checkbox":
        return "1" if is_ticked(value) else "0"
    if value is None:
        return ""
    return number_text(value)


def parse_multi(text):
    """'{"In village","Boat"}' -> ['In village', 'Boat']. Older plain text is one value."""
    if not text:
        return []
    if text.startswith("{") and text.endswith("}"):
        inner = text[1:-1]
        if not inner:
            return []
        return next(csv.reader([inner], escapechar="\\", doublequote=False, skipinitialspace=True))
    return [text]


def format_multi(values, choices):
    """The form QGIS writes, in the order of the choices."""
    order = [key for key, _ in choices]
    ordered = sorted(values, key=lambda v: order.index(v) if v in order else len(order))
    if not ordered:
        return ""
    quoted = ('"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"' for v in ordered)
    return "{" + ",".join(quoted) + "}"


def clean(field, text):
    """Undo what a browser does to line endings, so untouched text compares equal."""
    text = text or ""
    if field["kind"] == "textarea":
        return text.replace("\r\n", "\n").replace("\r", "\n")
    return text.replace("\r", "").replace("\n", "")


def submitted(field, form):
    """(original, new) strings for one field of a posted form."""
    name = field["column"]
    original = form.get("orig-" + name, "")
    if field["kind"] == "checkbox":
        return original or "0", "1" if form.get(name) else "0"
    if field["kind"] == "multiselect":
        picked = form.getlist(name)
        if set(picked) == set(parse_multi(original)):
            return original, original
        return original, format_multi(picked, field["choices"])
    if name not in form:
        return original, original
    return clean(field, original), clean(field, form.get(name))


def to_db(field, text, data_type):
    """A form string as a database value. Raises ValueError with a message."""
    if field["kind"] == "checkbox":
        if data_type == "boolean":
            return text == "1"
        return -1 if text == "1" else 0
    text = text.strip()
    if text == "":
        return None
    if data_type in NUMBER_TYPES:
        try:
            number = float(text)
        except ValueError:
            raise ValueError(f"{field['label']}: '{text}' is not a number")
        if not math.isfinite(number):
            raise ValueError(f"{field['label']}: '{text}' is not a number")
        if data_type in INTEGER_TYPES:
            if not number.is_integer():
                raise ValueError(f"{field['label']}: must be a whole number")
            return int(number)
        return number
    if field["kind"] == "date":
        match = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$", text) or \
            re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", text)
        if not match:
            raise ValueError(f"{field['label']}: use yyyy/mm/dd")
        a, b, c = (int(x) for x in match.groups())
        year, month, day = (a, b, c) if len(match.group(1)) == 4 else (c, a, b)
        try:
            date(year, month, day)
        except ValueError:
            raise ValueError(f"{field['label']}: '{text}' is not a date")
    return text
