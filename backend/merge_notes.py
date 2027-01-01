"""Joins two copies of the notes that were changed apart, the phone's and the server's.

`merge(base, mine, theirs)` takes each copy as {path: text}, where `base` is what both had when
they last agreed (empty if they never did). What only one copy changed is taken from it, in the
other's place for it, so a task that one side moved and the other edited is both. What both changed
differently stays as `mine` has it and is returned as a conflict, for the user to decide.
A change wins over a delete. No clock is read, and no file is read or written here.

A note is read as a tree: its headings, the tasks under them, and under a task its subtasks and
the lines of text. Tasks are known by their block ID wherever they are, text by what it says.
"""
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from backend.note import (
    H1, SECTION_HEADING, Note, estimate_minutes, fenced_lines, format_estimate, id_on, indent_of, is_checkbox,
    prefix_of, read_task_line, task_line
)

Notes = Dict[str, str]

ARCHIVE = "Archive/"
YEAR = "Year/"
# The fields of a task that are changed together, so that they are also decided together
GROUPS = {"title": ("title",), "due": ("due_date", "due_time", "deadline"), "recurring": ("recurring",),
          "priority": ("priority",), "duration": ("duration",), "section": ("section",)}
DONE = ("completed", "completion_date", "mark", "repeated")


@dataclass
class Node:
    key: tuple
    kind: str  # note, heading, task, item (a line of the Year with an ID) or text
    lines: List[str] = field(default_factory=list)
    blank: List[str] = field(default_factory=list)  # the empty lines after it
    parent: Optional[tuple] = None
    children: List[tuple] = field(default_factory=list)
    path: str = ""
    task: Optional[Dict[str, Any]] = None


@dataclass
class Merged:
    notes: Notes
    conflicts: List[Dict[str, Any]]
    # The tasks each side had that the result leaves out, as the other side deleted them
    removed_here: List[str]
    removed_there: List[str]


def _ids(notes: Notes) -> Counter:
    """How often each block ID is used: one used twice names a task only together with its note."""
    found = Counter()
    for path, text in notes.items():
        lines = Note(text).lines
        fenced = fenced_lines(lines)
        found.update(id_on(line) for i, line in enumerate(lines)
                     if i not in fenced and _has_id(path, line))
    return found


def _has_id(path: str, line: str) -> bool:
    return bool(id_on(line)) and (is_checkbox(line) or (path.startswith(YEAR) and line.startswith("- ")))


def _read_task(line: str) -> Dict[str, Any]:
    mark = line[line.find("- [") + 3]
    return {**read_task_line(line), "mark": None if mark in " xXvV" else mark}


def _tree(notes: Notes, shared: set) -> Dict[tuple, Node]:
    """The nodes of every note by key. `shared` are the IDs that more than one task uses."""
    nodes: Dict[tuple, Node] = {}
    for path, text in notes.items():
        note = Node(("note", path), "note", path=path)
        nodes[note.key] = note
        lines = Note(text).lines
        fenced = fenced_lines(lines)
        above: List[Tuple[int, Node]] = []  # the tasks the next line may be under
        section, last, i = note, note, 0
        while i < len(lines):
            line = lines[i]
            end = fenced.get(i, i)
            whole = lines[i:end + 1]
            i = end + 1
            if not line.strip():
                last.blank.append(line)
                continue
            indent = indent_of(line)
            while above and above[-1][0] >= indent:
                above.pop()
            code = len(whole) > 1 or end in fenced
            heading = not code and (H1.match(line) or SECTION_HEADING.match(line))
            parent = note if heading else above[-1][1] if above else section
            task = not code and is_checkbox(line)
            own = None if code or not _has_id(path, line) else id_on(line)
            if own:
                kind = "task" if task else "item"
                key = (kind, own, path) if own in shared else (kind, own)
            else:
                kind = "heading" if heading else "text"
                key = (*(() if parent is note else (parent.key,)), kind, path if parent.kind in ("note", "heading") else "",
                       "\n".join(part.strip() for part in whole))
            if not own or key in nodes:  # the same line once more
                number = 0
                while (*key, number) in nodes:
                    number += 1
                key = (*key, number)
            node = Node(key, kind, whole, parent=parent.key, path=path, task=_read_task(line) if own and task else None)
            nodes[key] = node
            parent.children.append(key)
            last = node
            if heading:
                section, above = node, []
            elif task:
                above.append((indent, node))
    return nodes


def _renamed(nodes: Dict[tuple, Node], names: Dict[tuple, tuple]) -> Dict[tuple, Node]:
    """The nodes under other keys; the key of a text holds that of the task it is under."""
    def new(key):
        if key is None or key in names:
            return names.get(key)
        return tuple(new(part) if isinstance(part, tuple) else part for part in key)

    for node in nodes.values():
        node.key, node.parent = new(node.key), new(node.parent)
        node.children = [new(child) for child in node.children]
    return {node.key: node for node in nodes.values()}


def _values(task: Dict[str, Any], names) -> Dict[str, Any]:
    return {name: task[name] for name in names}


def _written(lines: List[str]) -> List[str]:
    """Lines with their line ends, which a comparison of the lines leaves out."""
    return [line + getattr(line, "end", "") for line in lines]


class _Merge:
    def __init__(self, base: Notes, mine: Notes, theirs: Notes):
        here, there, was = ({task_id for task_id, times in _ids(notes).items() if times > 1}
                            for notes in (mine, theirs, base))
        shared = here | there
        self.texts = base, mine, theirs
        self.mine, self.theirs = (_tree(notes, shared) for notes in (mine, theirs))
        # One that was there twice and is not now: which of the two it is cannot be told, so it
        # counts as new on both sides, where nothing is taken for deleted
        self.base = _tree(base, shared | was)
        self.conflicts: List[Dict[str, Any]] = []
        self.values: Dict[tuple, Dict[str, Any]] = {}  # of the tasks whose line is neither copy's
        self.parents: Dict[tuple, tuple] = {}
        self.successors: Dict[tuple, tuple] = {}  # the next occurrence of a task that one side completed
        self._match_twins()

    # ---- Tasks made on both sides

    def _next_of(self, nodes: Dict[tuple, Node], key: tuple) -> Optional[tuple]:
        """The occurrence a side made by completing the repeating task `key`."""
        before, now = self.base.get(key), nodes.get(key)
        if not (before and now and before.task and before.task["recurring"] and not before.task["repeated"]
                and now.task and now.task["repeated"]):
            return None
        rule = before.task["title"], before.task["recurring"]
        found = [node for node in nodes.values() if node.task and node.key not in self.base
                 and (node.task["title"], node.task["recurring"]) == rule and node.path == before.path]
        return found[0].key if len(found) == 1 else None

    def _match_twins(self):
        """Gives one key to what is one task under two IDs: the next occurrence, where both sides
        completed the same repeating task, and, in copies that never met, a task that reads the same."""
        names: Dict[tuple, tuple] = {}

        def pair(mine: tuple, theirs: tuple):
            names[theirs] = mine
            left = [key for key in self.mine[mine].children if self.mine[key].task]
            for child in self.theirs[theirs].children:
                task = self.theirs[child].task
                twin = task and next((key for key in left if self.mine[key].task["title"] == task["title"]), None)
                if twin and child not in self.mine and twin not in self.theirs:
                    left.remove(twin)
                    pair(twin, child)

        self.twins = {}
        for key, node in self.base.items():
            if node.task:
                here, there = self._next_of(self.mine, key), self._next_of(self.theirs, key)
                if here and there and here != there and here not in self.theirs and there not in self.mine:
                    pair(here, there)
                    self.twins[here] = key
        if not self.base:
            def reading(nodes, node):
                task = {name: value for name, value in node.task.items() if name != "id"}
                under = tuple(sorted(str(nodes[key].task["title"] if nodes[key].task else nodes[key].lines)
                                     for key in node.children))
                return node.parent, str(sorted(task.items(), key=lambda item: item[0])), under

            left: Dict[tuple, List[tuple]] = {}
            for key, node in self.mine.items():
                if node.task and key not in self.theirs and self.mine[node.parent].kind != "task":
                    left.setdefault(reading(self.mine, node), []).append(key)
            for key, node in self.theirs.items():
                if node.task and key not in self.mine and self.theirs[node.parent].kind != "task":
                    same = left.get(reading(self.theirs, node))
                    if same:
                        pair(same.pop(0), key)
        if names:
            self.theirs = _renamed(self.theirs, names)
        for key, node in self.base.items():
            if node.task:
                following = self._next_of(self.mine, key) or self._next_of(self.theirs, key)
                if following:
                    self.successors[key] = following

    # ---- One task

    def _merge_task(self, key: tuple) -> None:
        """Works out the values of a task that both sides have and that differ."""
        mine, theirs = self.mine[key].task, self.theirs[key].task
        known = self.base.get(key) or self.base.get(self.twins.get(key))
        base = known.task if known else None
        result, conflicts = dict(mine), []
        for name, fields in GROUPS.items():
            ours, other = _values(mine, fields), _values(theirs, fields)
            was = _values(base, fields) if base else None
            if ours == other or other == was:
                continue
            if ours == was:
                result.update(other)
            elif name == "due" and key in self.twins:  # completed on two days: the later date holds
                result.update(max(ours, other, key=lambda values: str(values["due_date"] or values["deadline"] or "")))
            elif name == "recurring" and (mine["repeated"] or theirs["repeated"]):
                result["recurring"] = None  # the next occurrence has the rule
            else:
                conflicts.append({"field": name, "mine": ours, "theirs": other})
        result["is_deadline"] = bool(result["deadline"])
        was = set(base["labels"]) if base else set()
        gone = {label for label in was if label not in mine["labels"] or label not in theirs["labels"]}
        result["labels"] = [label for label in dict.fromkeys(mine["labels"] + theirs["labels"]) if label not in gone]
        if mine["spent"] != theirs["spent"]:  # each side adds what it archived
            before = estimate_minutes(base["spent"]) if base else 0
            added = [max(estimate_minutes(task["spent"]) - before, 0) for task in (mine, theirs)]
            total = before + sum(added) if base else max(added)
            result["spent"] = format_estimate(total) if total else None
        ours, other = _values(mine, DONE), _values(theirs, DONE)
        was = _values(base, DONE) if base else None
        if ours != other and other != was:
            if ours == was:
                result.update(other)
            elif mine["completed"] != theirs["completed"]:
                conflicts.append({"field": "completed", "mine": ours, "theirs": other})
        if not result["completed"] and result["mark"] is None and result["completion_date"]:
            result["completion_date"] = None
        self.values[key] = result
        if conflicts:
            self._conflict(key, conflicts)

    def _conflict(self, key: tuple, fields: List[Dict[str, Any]]) -> None:
        node = self.mine[key]
        self.conflicts.append({"id": key[1], "path": node.path, "kind": node.kind,
                               "title": node.task["title"] if node.task else node.lines[0].strip(), "fields": fields})

    def _carry_on(self) -> None:
        """One side completed a repeating task and the other edited it: the edit is meant for the
        series, so the next occurrence gets it too."""
        for key, following in self.successors.items():
            base = self.base[key].task
            sides = [(self.mine, self.theirs), (self.theirs, self.mine)]
            for done, other in sides:
                if following not in done or following in other or key not in other or other[key].task["repeated"]:
                    continue
                edited, task = other[key].task, self.values.get(following) or dict(done[following].task)
                for name in ("title", "priority", "duration", "recurring", "labels"):
                    if edited[name] != base[name] and task[name] == base[name]:
                        task[name] = edited[name]
                if task != done[following].task:
                    self.values[following] = task

    # ---- What stays, and where

    def _changed(self, nodes: Dict[tuple, Node], key: tuple) -> bool:
        before, now = self.base[key], nodes[key]
        if before.task:
            return before.task != now.task or before.parent != now.parent
        return before.kind == "item" and before.lines[0].strip() != now.lines[0].strip()

    def _parent(self, key: tuple) -> Optional[tuple]:
        mine, theirs, base = (nodes.get(key) for nodes in (self.mine, self.theirs, self.base))
        if mine and theirs:
            if mine.parent == theirs.parent or (base and theirs.parent == base.parent):
                return mine.parent
            if base and mine.parent == base.parent:
                return theirs.parent
            # Both moved it. Where one archived it, it is done; else it stays where mine has it.
            if theirs.path.startswith(ARCHIVE) and not mine.path.startswith(ARCHIVE) and base:
                return theirs.parent
            if not (mine.path.startswith(ARCHIVE) and base):
                self.moved_apart.append(key)
            return mine.parent
        node = mine or theirs
        # A subtask made on one side, under a task that the other completed: it is still to be done
        if node.task and not base and not node.task["completed"] and node.parent[0] == "task":
            other = self.theirs if mine else self.mine
            top = node.parent
            now, before = other.get(top), self.base.get(top)
            if now and before and now.path.startswith(ARCHIVE) and not before.path.startswith(ARCHIVE):
                if top in self.successors:
                    return self.successors[top]
                while self.base.get(top) and self.base[top].kind == "task":
                    top = self.base[top].parent
                return top
        return node.parent

    def _settle_places(self) -> Dict[tuple, bool]:
        """Which nodes stay. What one side deleted goes, unless the other changed it or keeps
        something under it."""
        self.moved_apart: List[tuple] = []
        keys = list(dict.fromkeys([*self.mine, *self.theirs]))
        stays = {}
        for key in keys:
            sides = [nodes for nodes in (self.mine, self.theirs) if key in nodes]
            kind = sides[0][key].kind
            stays[key] = len(sides) == 2 or key not in self.base or (
                kind in ("task", "item") and self._changed(sides[0], key))
            self.parents[key] = self._parent(key)
        for key in keys:  # no task may end up under itself
            seen, at = set(), key
            while at and at not in seen:
                seen.add(at)
                at = self.parents.get(at) or self._known(at).parent
                self.parents.setdefault(at, None) if at else None
            if at:
                raise ValueError("The two sides moved tasks under each other")
        waiting = [key for key in keys if stays[key]]
        while waiting:
            parent = self.parents[waiting.pop()]
            if parent and not stays.get(parent):
                stays[parent] = True
                self.parents.setdefault(parent, self._known(parent).parent)
                waiting.append(parent)
        for key in keys:  # the text of a task or section that stays after all stays with it
            node = self._known(key)
            if not stays[key] and node.kind == "text":
                other = self.theirs if key in self.mine else self.mine
                if stays.get(node.parent) and node.parent not in other:
                    stays[key] = True
        return stays

    def _known(self, key: tuple) -> Node:
        return self.mine.get(key) or self.theirs.get(key) or self.base[key]

    # ---- Writing

    def _order(self, parent: tuple, here: Dict[tuple, List[tuple]]) -> List[tuple]:
        """The children of a node: one side's order, with what only the other has put after the
        one it follows there."""
        wanted = here.get(parent, [])
        mine, theirs, base = ([key for key in nodes[parent].children if key in wanted] if parent in nodes else []
                              for nodes in (self.mine, self.theirs, self.base))
        unmoved = [key for key in mine if key in base] == [key for key in base if key in mine]
        first, second = (theirs, mine) if unmoved and theirs else (mine, theirs)
        order = list(first)
        placed = set(order)
        for i, key in enumerate(second):
            if key in placed:
                continue
            before = next((other for other in reversed(second[:i]) if other in placed), None)
            order.insert(order.index(before) + 1 if before else 0, key)
            placed.add(key)
        order += [key for key in wanted if key not in placed]
        if self._known(parent).kind == "task":  # text after a subtask is not read as the task's own
            above = {key for key in order if self._known(key).kind == "text" and self._is_above_subtasks(key)}
            order.sort(key=lambda key: key not in above)
        return order

    def _is_above_subtasks(self, key: tuple) -> bool:
        nodes = next(nodes for nodes in (self.mine, self.theirs, self.base) if key in nodes)
        beside = nodes[nodes[key].parent].children
        return not any(nodes[other].kind == "task" for other in beside[:beside.index(key)])

    def _source(self, key: tuple) -> Node:
        """The copy whose line is written: the one that changed it."""
        mine, theirs, base = (nodes.get(key) for nodes in (self.mine, self.theirs, self.base))
        if not (mine and theirs):
            return mine or theirs or base
        if base and mine.task:
            if mine.task != theirs.task:  # where it is indented is not a change of the task
                return theirs if mine.task == base.task else mine
        return theirs if base and _written(mine.lines) == _written(base.lines) else mine

    def _blank(self, key: tuple) -> List[str]:
        mine, theirs, base = (nodes.get(key) for nodes in (self.mine, self.theirs, self.base))
        if mine and theirs:
            return theirs.blank if base and _written(mine.blank) == _written(base.blank) else mine.blank
        return (mine or theirs or base).blank

    def _write_under(self, parent: tuple, here, prefixes: Dict[tuple, str], lines: List[str]) -> None:
        above = None  # the indentation of the task just above, which would take a deeper line for its own
        for key in self._order(parent, here):
            node = self._source(key)
            prefix = prefix_of(node.lines[0]) if self._keeps_prefix(key, prefixes) else self._new_prefix(key, here, prefixes)
            if above is not None and indent_of(prefix + "-") > indent_of(above + "-"):
                prefix = above
            above = prefix if node.kind == "task" else None
            self._write(key, prefix, here, prefixes, lines)

    def _write(self, key: tuple, prefix: str, here, prefixes: Dict[tuple, str], lines: List[str]) -> None:
        source = self._source(key)
        own = prefix_of(source.lines[0])
        prefixes[key] = prefix
        if key in self.values:
            lines.append(prefix + task_line({**self.values[key], "indent_level": 0, "id": key[1]}))
        else:
            lines += source.lines if prefix == own else [
                prefix + (line[len(own):] if line.startswith(own) else line.lstrip()) for line in source.lines]
        lines += self._blank(key)
        self._write_under(key, here, prefixes, lines)

    def _keeps_prefix(self, key: tuple, prefixes: Dict[tuple, str]) -> bool:
        """Whether a line stays indented as it is: what it is under is where it was."""
        source, parent = self._source(key), self.parents[key]
        if self._known(parent).kind != "task":
            return source.parent == parent or source.kind != "task"
        nodes = next(nodes for nodes in (self.mine, self.theirs, self.base) if nodes.get(key) is source)
        return source.parent == parent and prefix_of(nodes[parent].lines[0]) == prefixes[parent]

    def _new_prefix(self, key: tuple, here, prefixes: Dict[tuple, str]) -> str:
        parent = self.parents[key]
        if self._known(parent).kind != "task":
            return ""
        beside = [prefix_of(self._source(other).lines[0]) for other in here[parent]
                  if self._known(other).kind == "task" and self._keeps_prefix(other, prefixes)]
        return min(beside, key=indent_of) if beside else prefixes[parent] + ("\t" if "\t" in prefixes[parent] else "    ")

    def run(self) -> Merged:
        for key, node in self.mine.items():
            other = self.theirs.get(key)
            before = self.base.get(key)
            if not other:
                continue
            if node.task and node.task != other.task and not (before and before.task in (node.task, other.task)):
                self._merge_task(key)
            elif node.kind == "item":
                ours, others = node.lines[0].strip(), other.lines[0].strip()
                if ours != others and not (before and before.lines[0].strip() in (ours, others)):
                    self._conflict(key, [{"field": "line", "mine": ours, "theirs": others}])
        self._carry_on()
        stays = self._settle_places()
        for key in self.moved_apart:
            if stays[key] and self._known(key).task:
                place = [_place_name(nodes, key) for nodes in (self.mine, self.theirs)]
                if place[0] != place[1]:
                    self._conflict(key, [{"field": "place", "mine": place[0], "theirs": place[1]}])
        here: Dict[tuple, List[tuple]] = {}
        for key, stay in stays.items():
            if stay and self.parents[key]:
                here.setdefault(self.parents[key], []).append(key)
        base, mine, theirs = self.texts
        notes, prefixes = {}, {}
        for key, stay in stays.items():
            if key[0] != "note" or not stay:
                continue
            lines = list(self._blank(key))
            self._write_under(key, here, prefixes, lines)
            path = key[1]
            note = Note("")
            note.mark = Note(mine.get(path) or theirs.get(path) or base.get(path, "")).mark
            note.lines = lines
            notes[path] = note.text() if lines else ""
        self._check(notes, stays)
        tasks = {key for key, node in {**self.mine, **self.theirs}.items() if node.task}
        return Merged(notes, self.conflicts,
                      [self.mine[key].task["title"] for key in tasks if key in self.mine and not stays[key]],
                      [self.theirs[key].task["title"] for key in tasks if key in self.theirs and not stays[key]])

    def _check(self, notes: Notes, stays: Dict[tuple, bool]) -> None:
        """Reads the result back. Raises if a task or a line in it is not what was meant."""
        shared = {key[1] for key in stays if key[0] in ("task", "item") and len(key) > 2}
        read = _tree(notes, shared)
        for key, stay in stays.items():
            node = self._known(key)
            if not stay:
                continue
            if node.task:
                task = self.values.get(key) or self._source(key).task
                found = read.get(key)
                if not found or found.parent != self.parents[key] and _plain(found.parent) != _plain(self.parents[key]):
                    raise ValueError(f"A task would not be read back where it belongs: {task['title']}")
                if any(found.task[name] != task[name] for name in ("title", "completed", "recurring", "due_date", "priority")):
                    raise ValueError(f"A task would be read back as another: {task['title']}")
        for nodes in (self.mine, self.theirs):
            kept = Counter(line.strip() for key, node in nodes.items() if stays[key] and node.kind in ("text", "heading")
                           for line in node.lines)
            there = Counter(line.strip() for text in notes.values() for line in Note(text).lines)
            if kept - there:
                raise ValueError("Lines of text would be lost")


def _plain(key: Optional[tuple]) -> Optional[tuple]:
    """A heading's key without which of the same name it is."""
    return key[:-1] if key and key[0] == "heading" else key


def _place_name(nodes: Dict[tuple, Node], key: tuple) -> Dict[str, str]:
    node = nodes[key]
    top = node
    while nodes[top.parent].kind == "task":
        top = nodes[top.parent]
    heading = nodes[top.parent]
    section = heading.lines[0].lstrip("#").strip() if heading.kind == "heading" and not H1.match(heading.lines[0]) else "Default"
    return {"project": node.path.removesuffix(".md"), "section": section}


def merge(base: Notes, mine: Notes, theirs: Notes) -> Merged:
    """See the module. Notes that are the same everywhere need not be given."""
    try:
        return _Merge(base, mine, theirs).run()
    except Exception as error:  # whatever it is, both copies stay whole
        print(f"The notes could not be joined line by line: {error!r}")
        return _side_by_side(base, mine, theirs)


def _side_by_side(base: Notes, mine: Notes, theirs: Notes) -> Merged:
    """Both copies of each note that both changed, the server's under a name of its own."""
    notes, conflicts = {}, []
    for path in {*mine, *theirs}:
        was, ours, others = base.get(path), mine.get(path), theirs.get(path)
        if ours == others or others == was:
            kept = ours
        elif ours == was:
            kept = others
        else:
            kept = ours if ours is not None else others
            if ours is not None and others is not None:
                copy, number = f"{path.removesuffix('.md')} (from the server).md", 2
                while copy in mine or copy in theirs or copy in notes:
                    copy, number = f"{path.removesuffix('.md')} (from the server {number}).md", number + 1
                notes[copy] = others
                conflicts.append({"id": None, "path": path, "kind": "note", "title": path.removesuffix(".md"),
                                  "fields": [{"field": "note", "mine": path, "theirs": copy}]})
        if kept is not None:
            notes[path] = kept
    return Merged(notes, conflicts, [], [])
