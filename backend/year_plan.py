"""The Year: spans, the Great Deed, Raids and Oaths, one note per year (Year/2027.md).

A line under one of the headings below is one item:
    - 2027-02-12 → 2027-02-18 Ski trip [category:: Adventure] [pencilled:: yes] ^a1b2c3
Everything else in the note is left as it is written, but one of these headings goes with its last item.
"""
import json
import os
import re
from datetime import date
from typing import Any, Dict, List, Optional

from backend.activity_db import get_setting, set_setting
from backend.note import fenced_lines, generate_block_id
from backend.vault_parser import YEAR_FOLDER, get_vault_path, one_writer, vault_lock, write_atomic

HEADINGS = {"deed": "Great Deed", "raid": "Raids", "oath": "Oaths", "span": "Spans"}
KINDS = {heading.lower(): kind for kind, heading in HEADINGS.items()}
MONTH_PAIRS = ["Jan-Feb", "Mar-Apr", "May-Jun", "Jul-Aug", "Sep-Oct", "Nov-Dec"]
COLORS = ("fjord", "pine", "heather", "copper", "ice", "rose", "moss", "stone")
DEFAULT_CATEGORIES = [{"name": "Uni", "color": "heather"}, {"name": "Work", "color": "fjord"},
                      {"name": "Life", "color": "pine"}, {"name": "Adventure", "color": "copper"}]
MAX_DAYS = 366  # so that only the year before can reach into a year

DAY = r"\d{4}-\d{2}-\d{2}"
ITEM = re.compile(rf"- +(?!\[.\] )(?:(?P<first>{DAY})(?: *(?:→|->) *(?P<last>{DAY}))? +)?(?P<title>\S.*?)"
                  r"(?P<fields>(?: \[(?:category|pencilled|months|quarter):: [^\]]*\])*)(?: \^(?P<id>[\w-]+))?\s*")
FIELD = re.compile(r"\[(\w+):: ([^\]]*)\]")


class InvalidItem(ValueError):
    """An item or category that could not be written and read back as it is."""


def check_year(year: int) -> None:
    if not 1000 <= year <= 9999:
        raise InvalidItem("Not a year")


def year_file(year: int) -> str:
    check_year(year)
    return os.path.join(get_vault_path(), YEAR_FOLDER, f"{year}.md")


def _day(text: Optional[str]) -> Optional[date]:
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        raise InvalidItem(f"{text} is not a day")


def checked(item: Dict[str, Any]) -> Dict[str, Any]:
    """The item with its derived fields filled in. Raises InvalidItem if it makes no sense."""
    kind, first, last = item["kind"], _day(item["first"]), _day(item["last"])
    if kind not in HEADINGS:
        raise InvalidItem("Unknown kind")
    if not item["title"]:
        raise InvalidItem("It needs a name")
    if kind == "oath":
        if item["quarter"] not in (1, 2, 3, 4):
            raise InvalidItem("An Oath needs its quarter, 1 to 4")
        return {**item, "first": None, "last": None, "months": None, "pencilled": False}
    if not first:
        if last or kind == "span":
            raise InvalidItem("It needs a first day")
        if kind == "raid" and item["months"] not in range(1, 7):
            raise InvalidItem("A Raid needs its months or a first day")
        return {**item, "months": item["months"] if kind == "raid" else None, "quarter": None}
    last = last or first
    if last < first:
        raise InvalidItem("The last day is before the first")
    if (last - first).days >= MAX_DAYS:
        raise InvalidItem("It cannot be longer than a year")
    if first.year != item["year"]:
        raise InvalidItem(f"Its first day must be in {item['year']}")
    return {**item, "first": first.isoformat(), "last": last.isoformat(), "quarter": None,
            "months": (first.month + 1) // 2 if kind == "raid" else None}


def parse_line(line: str, kind: str, year: int) -> Optional[Dict[str, Any]]:
    match = ITEM.fullmatch(line)
    if not match:
        return None
    fields = dict(FIELD.findall(match["fields"]))
    months, quarter = fields.get("months"), fields.get("quarter", "")
    try:
        return checked({
            "id": match["id"], "year": year, "kind": kind, "title": match["title"].strip(),
            "first": match["first"], "last": match["last"],
            "category": fields.get("category", "").strip() or None,
            "pencilled": fields.get("pencilled") == "yes",
            "months": MONTH_PAIRS.index(months) + 1 if months in MONTH_PAIRS else None,
            "quarter": int(quarter) if quarter in ("1", "2", "3", "4") else None})
    except InvalidItem:
        return None


def build_line(item: Dict[str, Any]) -> str:
    days = item["first"] or ""
    if days and item["last"] != item["first"]:
        days += f" → {item['last']}"
    parts = ["-", days, item["title"]]
    if item["category"]:
        parts.append(f"[category:: {item['category']}]")
    if item["pencilled"]:
        parts.append("[pencilled:: yes]")
    if item["months"] and not item["first"]:
        parts.append(f"[months:: {MONTH_PAIRS[item['months'] - 1]}]")
    if item["quarter"]:
        parts.append(f"[quarter:: {item['quarter']}]")
    return " ".join(part for part in parts + [f"^{item['id']}"] if part)


def _read(path: str) -> List[str]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig") as f:  # a byte order mark is not text
        return f.read().splitlines()


def _write(path: str, lines: List[str]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write_atomic(path, "\n".join(lines).strip("\n") + "\n")


def _headings(lines: List[str]) -> List[tuple]:
    """(index, kind) of each heading; the kind is None for one that is not ours."""
    fenced = fenced_lines(lines)
    return [(i, KINDS.get(line.lstrip("#").strip().lower())) for i, line in enumerate(lines)
            if i not in fenced and re.match(r"#{1,6} ", line)]


def _scan(lines: List[str], year: int) -> List[Dict[str, Any]]:
    """The items in a note, each with the index of its line."""
    fenced, marks, kind, found = fenced_lines(lines), dict(_headings(lines)), None, []
    for index, line in enumerate(lines):
        if index in fenced:
            continue
        if index in marks:
            kind = marks[index]
        elif kind:
            item = parse_line(line, kind, year)
            if item:
                found.append({**item, "line": index})
    return found


@one_writer
def _load(year: int) -> List[Dict[str, Any]]:
    """The items of one note. Those written by hand get an ID, as tasks do."""
    path = year_file(year)
    lines = _read(path)
    items, taken, changed = _scan(lines, year), set(), False
    for item in items:
        if not item["id"] or item["id"] in taken:
            line = lines[item["line"]].rstrip()
            if item["id"]:  # a copied line brought it along
                line = line[:-len(item["id"]) - 1].rstrip()
            item["id"] = generate_block_id()
            lines[item["line"]] = f"{line} ^{item['id']}"
            changed = True
        taken.add(item["id"])
    if changed:
        _write(path, lines)
    return items


def get_year(year: int) -> List[Dict[str, Any]]:
    """Everything that shows in a year, with what runs into it from the year before."""
    check_year(year)
    with vault_lock:
        before = [i for i in _load(year - 1) if (i["last"] or "") >= f"{year}-01-01"] if year > 1000 else []
        items = before + _load(year)
    return [{key: value for key, value in item.items() if key != "line"} for item in items]


def _take(lines: List[str], items: List[Dict[str, Any]], item_id: str) -> List[str]:
    """Removes an item's line and the indented lines under it, and returns them."""
    start = next(i["line"] for i in items if i["id"] == item_id)
    end = start + 1
    for index in range(start + 1, len(lines)):
        if not lines[index].strip():
            continue  # belongs to the item only if more of it follows
        if lines[index][0] not in " \t":
            break
        end = index + 1
    block = lines[start:end]
    del lines[start:end]
    return block


def _put(lines: List[str], block: List[str], item: Dict[str, Any]) -> None:
    """Adds a block at the end of its heading, which is made if it is missing."""
    if not lines:
        lines.append(f"# {item['year']}")
    marks = _headings(lines)
    order = list(HEADINGS)
    heading = next((i for i, kind in marks if kind == item["kind"]), None)
    if heading is None:
        later = next((i for i, kind in marks if kind and order.index(kind) > order.index(item["kind"])), None)
        new = [f"## {HEADINGS[item['kind']]}", *block]
        if later is None:
            while lines and not lines[-1].strip():
                lines.pop()
            lines.extend(["", *new])
        else:
            lines[later:later] = [*new, ""]
        return
    end = next((i for i, _ in marks if i > heading), len(lines))
    while end > heading + 1 and not lines[end - 1].strip():
        end -= 1
    lines[end:end] = block


@one_writer
def save_item(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Adds an item, or changes the one with its `id` in the note of `year`. None if that one
    is gone. A span is kept in the note of the year it starts in.

    A new one may bring `new_id`: if the note already holds it, the item was saved and only the
    answer was lost, so that one is changed."""
    home = item["year"]
    check_year(home)
    item = {**item, "title": " ".join(item["title"].split()), "category": (item["category"] or "").strip() or None}
    first = _day(item["first"])
    if item["kind"] == "span" and first:
        item["year"] = first.year
        check_year(first.year)
    new_id = item.pop("new_id", None)
    if not item["id"] and new_id and any(i["id"] == new_id for i in _load(home)):
        item["id"] = new_id
    item = checked(item)
    known = _load(home) if item["id"] else []
    old = next((i for i in known if i["id"] == item["id"]), None)
    if item["id"] and not old:
        return None

    path, moved = year_file(item["year"]), bool(old) and item["year"] != home
    lines = _read(path)
    there = _scan(lines, item["year"])
    if item["kind"] == "deed" and any(i["kind"] == "deed" and (moved or i["id"] != item["id"]) for i in there):
        raise InvalidItem(f"{item['year']} already has its Great Deed")
    if not old or moved:
        taken = {i["id"] for i in there}
        item["id"] = item["id"] or new_id
        while not item["id"] or item["id"] in taken:
            item["id"] = generate_block_id()
    line = build_line(item)
    if parse_line(line, item["kind"], item["year"]) != item:
        raise InvalidItem("That name cannot be saved: leave out dates at its start and [field:: value]")

    if old and not moved and old["kind"] == item["kind"]:
        lines[old["line"]] = line
        _write(path, lines)
        return item
    source, under = _read(year_file(home)) if moved else lines, []
    if old:
        under = _take(source, known, old["id"])[1:]
        _drop_empty_heading(source, old["kind"])
    _put(lines, [line, *under], item)
    _write(path, lines)  # before the old note, so a crash between them loses nothing
    if moved:
        _write(year_file(home), source)
    return item


def _drop_empty_heading(lines: List[str], kind: str) -> None:
    """Removes the heading of `kind` if what was just taken from under it was the last."""
    marks = _headings(lines)
    for position, (index, found) in enumerate(marks):
        end = marks[position + 1][0] if position + 1 < len(marks) else len(lines)
        if found == kind and not any(line.strip() for line in lines[index + 1:end]):
            del lines[index:end]
            return


@one_writer
def delete_item(year: int, item_id: str) -> Optional[Dict[str, Any]]:
    """The deleted item, or None if there was none."""
    path, items = year_file(year), _load(year)
    lines = _read(path)
    item = next((i for i in items if i["id"] == item_id), None)
    if not item:
        return None
    _take(lines, items, item_id)
    _drop_empty_heading(lines, item["kind"])
    _write(path, lines)
    return item


def get_categories() -> List[Dict[str, str]]:
    stored = get_setting("year_categories")
    return json.loads(stored) if stored else DEFAULT_CATEGORIES


@one_writer
def set_categories(categories: List[Dict[str, Optional[str]]]) -> List[Dict[str, str]]:
    """Replaces the list. An entry with `was` is that category renamed, in every year."""
    result, renamed = [], {}
    for category in categories:
        name = " ".join((category["name"] or "").split())
        if not name or "]" in name or "[" in name:
            raise InvalidItem("A category needs a name without square brackets")
        if category["color"] not in COLORS:
            raise InvalidItem("Unknown colour")
        if name.lower() in (c["name"].lower() for c in result):
            raise InvalidItem(f"There are two categories called {name}")
        result.append({"name": name, "color": category["color"]})
        if category.get("was") and category["was"] != name:
            renamed[category["was"]] = name

    folder = os.path.join(get_vault_path(), YEAR_FOLDER)
    if renamed and os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            if not re.fullmatch(r"[1-9]\d{3}\.md", name):
                continue
            year = int(name[:4])
            items, lines = _load(year), _read(year_file(year))
            hit = [i for i in items if i["category"] in renamed]
            for item in hit:
                line = lines[item["line"]]
                fields = ITEM.fullmatch(line).start("fields")  # the name may hold the same text
                lines[item["line"]] = line[:fields] + re.sub(
                    r"\[category:: [^\]]*\]", lambda _: f"[category:: {renamed[item['category']]}]", line[fields:])
            if hit:
                _write(year_file(year), lines)
    set_setting("year_categories", json.dumps(result))
    return result
