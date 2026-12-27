"""One analysed paper as ``ask_paper`` reads it (:mod:`.ask`): its items in reading order, cut into
sections that can be opened one by one, and a record of what was opened.

An item is shown as ``[key] (p. n) text``, so whoever reads it can cite the key."""

from __future__ import annotations

from dataclasses import dataclass, field

from . import items

READ_CHARS = 12_000  # one read; a longer section goes on with ``start``
CAPTION_CHARS = 120  # of a figure's or table's caption in the outline
AROUND = 3  # sentences shown before and after a sentence that is read by its key
REFERENCES = "sec:references"
_KINDS = ["section", "sentence", "figure", "table", "equation", "reference"]


def line(row: dict) -> str:
    label = f"{row['label']}: " if row["label"] and row["kind"] not in ("sentence", "section") else ""
    head = f"\n## [{row['key']}]" if row["kind"] == "section" else f"[{row['key']}]"
    return f"{head} (p. {row['page'] or '?'}) {label}{row['text']}"


def _text(row: dict) -> str:
    data = row["data"] or {}
    text = row["text"] or data.get("caption") or ""
    if row["kind"] == "equation":
        return data.get("latex") or text
    more = {"table": lambda: items.table_markdown(data), "figure": lambda: str(data.get("description") or "")}
    extra = more[row["kind"]]() if row["kind"] in more else ""
    return "\n".join(p for p in (text, extra) if p)


@dataclass
class Document:
    file_id: str
    title: str
    rows: list[dict]
    sections: dict[str, list[dict]] = field(default_factory=dict)  # key → its rows, heading first
    shown: set[str] = field(default_factory=set)  # keys of the items the model has seen

    def __post_init__(self) -> None:
        self.by_key = {r["key"]: r for r in self.rows}
        headings = {r["key"] for r in self.rows if r["kind"] == "section"}
        current = None
        for r in self.rows:
            if r["kind"] == "section":
                current = r["key"]
            if r["kind"] == "reference":
                at = REFERENCES
            elif not headings:  # a partial analysis knows no sections: its pages stand in for them
                at = f"page:{r['page'] or 1}"
            else:
                at = r["section_key"] if r["section_key"] in headings else current or "front"
            self.sections.setdefault(r["key"] if r["kind"] == "section" else at, []).append(r)

    def chars(self, rows: list[dict] | None = None) -> int:
        return sum(len(line(r)) + 1 for r in (self.rows if rows is None else rows))

    def whole(self) -> str:
        self.shown.update(self.by_key)
        return "\n".join(line(r) for r in self.rows)

    def name(self, key: str) -> str:
        head = self.by_key.get(key)
        title = (head["label"] or head["text"]) if head else ""
        return f"{key} {title}".strip()

    def outline(self) -> str:
        """Every section with its size, every figure and table with the start of its caption."""
        out = [f"{self.name(key)} ({self.chars(rows)} characters)" for key, rows in self.sections.items()]
        out += [f"{r['key']} (p. {r['page'] or '?'}) {r['label'] or ''}: {r['text'][:CAPTION_CHARS]}"
                for r in self.rows if r["kind"] in ("figure", "table")]
        return "\n".join(out)

    def _section(self, key: str) -> list[dict]:
        """A section's rows, its subsections' included (``sec:3`` has ``sec:3.1``)."""
        return [r for k, rows in self.sections.items() if k == key or k.startswith(key + ".") for r in rows]

    def read(self, key: str, start: str | None = None) -> str:
        """A section (from item ``start`` on), or one item, a sentence with its neighbours. Raises
        ``LookupError`` for a key the paper does not have."""
        rows = self._section(key)
        if not rows:
            return self._item(key)
        if start:
            at = next((i for i, r in enumerate(rows) if r["key"] == start), None)
            if at is None:
                raise LookupError(f"{start!r} is not in {key}")
            rows = rows[at:]
        out, size = [], 0
        for r in rows:
            text = self._show(r)
            if out and size + len(text) > READ_CHARS:
                out.append(f'… goes on: read(key="{key}", start="{r["key"]}")')
                break
            out.append(text)
            size += len(text) + 1
            self._mark(r)
        return "\n".join(out)

    def _item(self, key: str) -> str:
        if key not in self.by_key:
            raise LookupError(f"the paper has no item {key!r}; keys are in the outline and in what you read")
        rows = [self.by_key[key]]
        if rows[0]["kind"] == "sentence":
            sentences = [r for r in self.rows if r["kind"] == "sentence"]
            at = next(i for i, r in enumerate(sentences) if r["key"] == key)
            rows = sentences[max(0, at - AROUND):at + AROUND + 1]
        for r in rows:
            self._mark(r)
        return "\n".join(self._show(r) for r in rows)

    @staticmethod
    def _show(row: dict) -> str:
        text = line(row)
        return text if len(text) <= READ_CHARS else text[:READ_CHARS] + " … (cut, too long)"

    def _mark(self, row: dict) -> None:
        """An item counts as read when it was shown to its end."""
        if len(line(row)) <= READ_CHARS:
            self.shown.add(row["key"])

    def parts(self, size: int) -> list[list[dict]]:
        """The text without the bibliography in pieces of about ``size`` characters, cut at section
        borders where possible."""
        out: list[list[dict]] = []
        room = 0
        for key, rows in self.sections.items():
            if key == REFERENCES:
                continue
            if self.chars(rows) > room and room < size // 2:  # does not fit, and the piece is well filled
                room = 0
            for r in rows:
                n = len(line(r)) + 1
                if not out or n > room and room < size:
                    out.append([])
                    room = size
                out[-1].append(r)
                room -= n
        return out

    def coverage(self) -> tuple[list[str], list[str]]:
        """``(sections read to the end, sections not or only partly read)``, the bibliography aside."""
        read, unread = [], []
        for key, rows in self.sections.items():
            content = [r for r in rows if r["kind"] != "section"]
            if key == REFERENCES or not content:
                continue
            (read if all(r["key"] in self.shown for r in content) else unread).append(self.name(key))
        return read, unread


def load(conn, file_id: str, title: str) -> Document:
    """Sentences carry the running text; paragraphs, pages and captions would only repeat it."""
    rows = conn.execute(
        "SELECT kind, key, label, text, data, section_key, locator->'page' AS page FROM items "
        "WHERE file_id = %s AND kind = ANY(%s) ORDER BY ordinal, id", (file_id, _KINDS)).fetchall()
    return Document(str(file_id), title, [{**r, "text": _text(r)} for r in rows])
