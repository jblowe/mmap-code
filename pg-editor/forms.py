"""Values on their way to an HTML form and back.

The rule throughout: a value the user did not change is never written. Browsers
alter some values merely by showing them (a text input drops line breaks, a date
or number input blanks what it cannot parse), so every editable field is sent with
a hidden copy of what was shown, and only differences are saved.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterable, Mapping

_NUMBER = re.compile(r"(small|big)?(int(eger|2|4|8)?|serial)\b|numeric|decimal|real|double|float")


def input_type_for_pg(pg_type: str) -> str:
    """"number", "checkbox", "date" or "text". Times and timestamps are text: a
    datetime-local input cannot hold a time zone."""
    t = (pg_type or "").lower().strip()
    if t.endswith("[]"):
        return "text"
    if _NUMBER.match(t):
        return "number"
    if t.startswith("bool"):
        return "checkbox"
    if t == "date":
        return "date"
    return "text"


def is_long_text(pg_type: str) -> bool:
    """Columns that may hold several lines, so need a textarea."""
    t = (pg_type or "").lower().strip()
    return t == "text" or t.startswith("character") or t.startswith("json")


def display_value(value: Any) -> str:
    """A database value as the page shows it. NULL is empty, not "None"."""
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def normalize_value_for_db(pg_type: str, raw: Any) -> Any:
    """Convert a string from an HTML form into something to give the database.
    Keep it conservative; Postgres coerces most strings itself."""
    if isinstance(raw, str):
        raw = raw.strip()
    if input_type_for_pg(pg_type) == "checkbox":
        if raw is None:
            return None
        return raw in (True, "true", "t", "1", 1, "on", "yes", "y")
    if raw == "":
        return None
    return raw


def _lines(s: str) -> str:
    """Browsers send line breaks as CRLF whatever they were."""
    return (s or "").replace("\r\n", "\n").replace("\r", "\n")


def changed_values(columns: Iterable, form: Mapping[str, str], prefix: str) -> Dict[str, Any]:
    """{column: new value} for the fields that differ from what was shown.

    A column named c is sent as <prefix>c, with what was shown in orig-<prefix>c.
    A column with no orig- field was not on the page and is left alone.
    """
    changes: Dict[str, Any] = {}
    for column in columns:
        field = f"{prefix}{column.name}"
        orig = f"orig-{field}"
        if orig not in form:
            continue
        if input_type_for_pg(column.data_type) == "checkbox":
            new = "on" if field in form else ""     # unchecked boxes are not sent
        elif field in form:
            new = form[field]
        else:
            continue
        new = _lines(new)
        if new == _lines(form[orig]):
            continue
        changes[column.name] = normalize_value_for_db(column.data_type, new)
    return changes
