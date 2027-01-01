"""Converting between tblSite values and form strings. No database access here."""
from __future__ import annotations

import csv
import math
import re
from datetime import datetime

NUMBER_TYPES = {"real", "double precision", "numeric", "integer", "smallint", "bigint"}
INTEGER_TYPES = {"integer", "smallint", "bigint"}


def read_only(field, data_type):
    """Fields set by the system. Neither shown as inputs nor read from a form.

    Decided by the column's type in the database, and by the form definition,
    because some dates (Site_Date) are stored as text.
    """
    return data_type.startswith(("date", "timestamp")) or field["kind"] in ("date", "photo")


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


def read_date(text):
    """(datetime, has a time) from stored text, or None if it cannot be read.

    Takes year/month/day, and the month/day/year of older records.
    """
    text = str(text or "").strip()
    match = re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})(.*)$", text)
    if match:
        year, month, day, rest = match.groups()
    else:
        match = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4}|\d{2})(.*)$", text)
        if not match:
            return None
        month, day, year, rest = match.groups()
    year = int(year) + (2000 if len(year) == 2 else 0)
    hour = minute = second = 0
    time = re.match(r"[ T]+(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([AaPp][Mm])?", rest)
    if time:
        hour, minute, second = int(time[1]), int(time[2]), int(time[3] or 0)
        if time[4]:
            hour = hour % 12 + (12 if time[4].upper() == "PM" else 0)
    try:
        return datetime(year, int(month), int(day), hour, minute, second), bool(time)
    except ValueError:
        return None


def iso_date(value):
    """ISO-8601 for display. A date without a time stays without one;
    text that cannot be read is shown as it is."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    found = read_date(value)
    if not found:
        return str(value)
    when, timed = found
    return when.isoformat(timespec="seconds") if timed else when.date().isoformat()


def date_key(value):
    """For sorting; '' if the date cannot be read."""
    found = read_date(value)
    return found[0].isoformat() if found else ""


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


AS_TYPED = ("Site_Name", "Site_Short")


def to_db(field, text, data_type):
    """A form string as a database value. Raises ValueError with a message."""
    if field["kind"] == "checkbox":
        if data_type == "boolean":
            return text == "1"
        return -1 if text == "1" else 0
    # names are kept as typed: the database refuses stray spaces, for the user to fix
    if field["column"] not in AS_TYPED:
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
    return text
