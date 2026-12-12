"""Server-side spell checking for the LaTeX editor (Monaco cannot use the browser's checker).

The engine is spylls (MPL-2.0, a pure-Python port of Hunspell) with the Hunspell dictionaries
``en_US`` and ``de_DE_frami`` (GPL/LGPL data, server-side only, never sent to the browser) from
``settings.spell_dict_dirs``. The browser sends only the words of the prose it wants checked;
results are cached per (language, word). Suggestions are slow for unknown words (up to ~0.5 s
each), so one request spends at most :data:`SUGGEST_BUDGET` seconds on them and marks the rest
``None`` (the editor asks for those again, one word at a time, when the user opens the quick fix).

Each project's own dictionary is ``settings.spell_words`` (a list of words the check accepts).
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from itertools import islice
from pathlib import Path

from psycopg.types.json import Jsonb

from ..access.common import AccessError
from ..config import settings
from ..projects.registry import MAX_SPELL_WORDS

LANGS = {"en": ("en_US",), "de": ("de_DE_frami", "de_DE")}
MAX_WORDS = 2000
MAX_WORD_LEN = 64
MAX_SUGGESTIONS = 5
MAX_PROJECT_WORDS = MAX_SPELL_WORDS
SUGGEST_BUDGET = 1.5  # seconds of suggestion search per request

_dicts: dict[str, object] = {}
_load_lock = threading.Lock()


class _Lru(OrderedDict):
    def __init__(self, size: int) -> None:
        super().__init__()
        self.size = size
        self.lock = threading.Lock()

    def get_(self, key):
        with self.lock:
            if key in self:
                self.move_to_end(key)
                return self[key]
        return None

    def put(self, key, value) -> None:
        with self.lock:
            self[key] = value
            self.move_to_end(key)
            while len(self) > self.size:
                self.popitem(last=False)


_known = _Lru(200_000)
_suggested = _Lru(20_000)


def _find(lang: str) -> Path | None:
    for folder in settings.spell_dict_dirs:
        for name in LANGS[lang]:
            base = Path(folder) / name
            if base.with_suffix(".aff").is_file() and base.with_suffix(".dic").is_file():
                return base
    return None


def dictionary(lang: str):
    """The loaded dictionary of ``lang`` (loaded once per process; German takes ~5 s)."""
    if lang in _dicts:
        return _dicts[lang]
    with _load_lock:
        if lang not in _dicts:
            base = _find(lang)
            if base is None:
                raise AccessError(f"No {lang} spelling dictionary is installed on the server.",
                                  "spellcheck_unavailable", 503)
            from spylls.hunspell import Dictionary  # noqa: PLC0415 (heavy import, only when used)

            _dicts[lang] = Dictionary.from_files(str(base))
    return _dicts[lang]


def is_correct(lang: str, word: str) -> bool:
    cached = _known.get_((lang, word))
    if cached is None:
        cached = bool(dictionary(lang).lookup(word))
        _known.put((lang, word), cached)
    return cached


def suggestions(lang: str, word: str) -> list[str]:
    cached = _suggested.get_((lang, word))
    if cached is None:
        cached = list(islice(dictionary(lang).suggest(word), MAX_SUGGESTIONS))
        _suggested.put((lang, word), cached)
    return cached


def check(lang: str, words: list[str], accepted: set[str], suggest: bool = True) -> list[dict]:
    """Misspelled words of ``words`` (unique, in order) with up to 5 suggestions each; ``None``
    where the suggestion budget ran out. ``accepted`` = the project dictionary."""
    folded = {w.casefold() for w in accepted}
    out: list[dict] = []
    deadline = time.monotonic() + SUGGEST_BUDGET
    for word in dict.fromkeys(words):
        if not word or word in accepted or word.casefold() in folded or is_correct(lang, word):
            continue
        cached = _suggested.get_((lang, word))
        if cached is None and suggest and time.monotonic() < deadline:
            cached = suggestions(lang, word)
        out.append({"word": word, "suggestions": cached})
    return out


def project_words(conn, project_id: str) -> set[str]:
    row = conn.execute("SELECT settings->'spell_words' AS words FROM projects WHERE id = %s",
                       (project_id,)).fetchone()
    words = row["words"] if row else None
    return {w for w in words if isinstance(w, str)} if isinstance(words, list) else set()


def add_project_word(conn, project_id: str, word: str) -> list[str]:
    """Append ``word`` to ``settings.spell_words`` atomically (no lost update between browsers)."""
    words = project_words(conn, project_id)
    if word not in words and len(words) >= MAX_PROJECT_WORDS:
        raise AccessError(f"The project dictionary is full ({MAX_PROJECT_WORDS} words).", "invalid", 422)
    row = conn.execute(
        "UPDATE projects SET settings = jsonb_set(settings, '{spell_words}',"
        " CASE WHEN coalesce(settings->'spell_words', '[]'::jsonb) ? %s"
        " THEN settings->'spell_words' ELSE coalesce(settings->'spell_words', '[]'::jsonb) || %s END),"
        " updated_at = now() WHERE id = %s RETURNING settings->'spell_words' AS words",
        (word, Jsonb([word]), project_id),
    ).fetchone()
    return list(row["words"]) if row else []
