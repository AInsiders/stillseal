"""Credential records inside the authenticated, encrypted Stillseal vault payload."""

from copy import deepcopy
import re
import secrets


class PasswordError(ValueError):
    """A password manager error suitable for the local interface."""


_MAX_CATEGORIES = 100
_MAX_ENTRIES = 1000
_MAX_FIELDS = 16
_ID = re.compile(r"[a-f0-9]{32}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_PROPERTIES = {"id", "title", "username", "url", "password", "notes", "categoryId", "favorite", "fields"}
_SUMMARY = ("id", "title", "username", "categoryId", "favorite")
READ_OPERATIONS = {"listPasswords", "getPassword", "copyPassword"}
OPERATIONS = READ_OPERATIONS | {"savePassword", "deletePassword", "savePasswordCategory", "deletePasswordCategory"}


def empty():
    return {"categories": [], "entries": []}


def _text(value, label, limit, *, name=False, single_line=False):
    if not isinstance(value, str):
        raise PasswordError(f"Enter a valid {label}.")
    if name:
        value = value.strip(" ")
        if not value:
            raise PasswordError(f"Enter a {label}.")
    if len(value) > limit:
        raise PasswordError(f"The {label} is too long.")
    try:
        units = len(value.encode("utf-16-le")) // 2
    except UnicodeEncodeError:
        raise PasswordError(f"The {label} contains invalid Unicode.") from None
    if units > limit:
        raise PasswordError(f"The {label} is too long.")
    if (single_line or name) and _CONTROL.search(value):
        raise PasswordError(f"The {label} cannot contain control characters.")
    return value


def _valid_id(value):
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def _find(rows, row_id):
    if _valid_id(row_id):
        for row in rows:
            if row["id"] == row_id:
                return row
    raise PasswordError("This password manager item is unavailable.")


def _entry(data, row_id, categories):
    if not isinstance(data, dict) or data.keys() - _PROPERTIES:
        raise PasswordError("Enter a valid password manager entry.")
    category = data.get("categoryId", "")
    if not isinstance(category, str) or category and category not in categories:
        raise PasswordError("Choose an existing category.")
    favorite = data.get("favorite", False)
    if type(favorite) is not bool:
        raise PasswordError("The favorite setting is invalid.")
    fields = data.get("fields", [])
    if not isinstance(fields, list) or len(fields) > _MAX_FIELDS:
        raise PasswordError("An entry supports up to 16 custom fields.")
    custom = []
    for item in fields:
        if not isinstance(item, dict) or set(item) != {"label", "value"}:
            raise PasswordError("Give each custom field a label and a value.")
        custom.append({"label": _text(item["label"], "field label", 64, name=True),
                       "value": _text(item["value"], "field value", 4096)})
    return {"id": row_id,
            "title": _text(data.get("title", ""), "title", 120, name=True),
            "username": _text(data.get("username", ""), "username", 512, single_line=True),
            "password": _text(data.get("password", ""), "password", 4096),
            "url": _text(data.get("url", ""), "website", 2048, single_line=True),
            "notes": _text(data.get("notes", ""), "note", 16384),
            "categoryId": category, "favorite": favorite, "fields": custom}


def validate(manager):
    """Fully validate authenticated storage before installing or restoring a vault."""
    if (not isinstance(manager, dict) or set(manager) != {"categories", "entries"}
            or not isinstance(manager["categories"], list) or not isinstance(manager["entries"], list)
            or len(manager["categories"]) > _MAX_CATEGORIES or len(manager["entries"]) > _MAX_ENTRIES):
        raise PasswordError("Invalid password manager records.")
    categories = set()
    names = set()
    for row in manager["categories"]:
        if (not isinstance(row, dict) or set(row) != {"id", "name"} or not _valid_id(row["id"])
                or row["id"] in categories or _text(row["name"], "category name", 64, name=True) != row["name"]
                or row["name"] in names):
            raise PasswordError("Invalid password manager category.")
        categories.add(row["id"])
        names.add(row["name"])
    entries = set()
    for row in manager["entries"]:
        if (not isinstance(row, dict) or not _valid_id(row.get("id")) or row["id"] in entries
                or _entry(row, row["id"], categories) != row):
            raise PasswordError("Invalid password manager entry.")
        entries.add(row["id"])


def read(manager, operation, data):
    if operation == "listPasswords":
        return {"categories": deepcopy(manager["categories"]),
                "entries": [{key: row[key] for key in _SUMMARY} for row in manager["entries"]]}
    entry = _find(manager["entries"], data.get("id"))
    if operation == "copyPassword":
        if not entry["password"]:
            raise PasswordError("This entry has no password to copy.")
        return entry["password"]
    if operation != "getPassword":
        raise PasswordError("This password manager operation is unavailable.")
    return deepcopy(entry)


def _upsert(rows, row_id, limit, build):
    if row_id == "":
        if len(rows) >= limit:
            raise PasswordError(f"This vault supports up to {limit:,} of these items.")
        used = {row["id"] for row in rows}
        row_id = secrets.token_hex(16)
        while row_id in used:
            row_id = secrets.token_hex(16)
        rows.append(build(row_id))
    else:
        existing = _find(rows, row_id)
        existing.update(build(row_id))
    return row_id


def edit(manager, operation, data):
    """Mutate an isolated copy. The caller atomically publishes it after validation."""
    entries, categories = manager["entries"], manager["categories"]
    if operation == "savePassword":
        entry = data.get("entry")
        if not isinstance(entry, dict):
            raise PasswordError("Enter a valid password manager entry.")
        category_ids = {row["id"] for row in categories}
        return _upsert(entries, entry.get("id", ""), _MAX_ENTRIES,
                       lambda row_id: _entry(entry, row_id, category_ids))
    if operation == "savePasswordCategory":
        row_id = data.get("id", "")
        name = _text(data.get("name", ""), "category name", 64, name=True)
        if any(category["id"] != row_id and category["name"] == name for category in categories):
            raise PasswordError("A category with that name already exists.")
        return _upsert(categories, row_id, _MAX_CATEGORIES, lambda key: {"id": key, "name": name})
    row_id = data.get("id")
    if operation == "deletePasswordCategory":
        categories.remove(_find(categories, row_id))
        for row in entries:
            if row["categoryId"] == row_id:
                row["categoryId"] = ""
    elif operation == "deletePassword":
        entries.remove(_find(entries, row_id))
    else:
        raise PasswordError("This password manager operation is unavailable.")
    return True
