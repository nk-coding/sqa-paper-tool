"""Keep secrets out of log records: share tokens, agent tokens and ``?share=`` query values.

``ScrubSecrets`` is a ``logging.Filter`` that rewrites a record's message and string arguments:

- ``share=<value>`` (query strings of EventSource, PDF and websocket URLs) → ``share=***``
- ``/git/s/<token>/`` (git smart-HTTP paths) → ``/git/s/***/``
- ``sqa_share_…``, ``sqa_pat_…`` and ``sqa_git_<prefix>_<secret>`` anywhere → the prefix stays
  (it is the non-secret lookup key shown in the UI), the secret becomes ``***``

``install()`` puts the filter on the ``uvicorn``, ``uvicorn.access`` and ``uvicorn.error`` loggers,
the root logger and every handler of these (a logger's filters do not see records that
propagate from child loggers, its handlers' filters do). It is idempotent; ``serve`` calls it
before uvicorn starts and the app factory again once uvicorn has configured its handlers.
"""

from __future__ import annotations

import logging
import re

_PATTERNS = (
    (re.compile(r"(/git/s/)[^/\s\"'?#]+"), r"\1***"),
    (re.compile(r"(?<![A-Za-z0-9_])(share=)[^&\s\"'#]+"), r"\1***"),
    (re.compile(r"\b(sqa_(?:share|pat|git)_[A-Za-z0-9]{12}_)[A-Za-z0-9_-]+"), r"\1***"),
    (re.compile(r"\b(sqa_(?:share|pat|git)_)(?![A-Za-z0-9]{12}_\*\*\*)[A-Za-z0-9_-]+"), r"\1***"),
)
LOGGERS = ("", "uvicorn", "uvicorn.access", "uvicorn.error")


def scrub(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def _scrub_arg(value: object) -> object:
    return scrub(value) if isinstance(value, str) else value


class ScrubSecrets(logging.Filter):
    """Redacts tokens in ``record.msg`` and its arguments; never drops a record."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = scrub(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(_scrub_arg(a) for a in record.args)
        elif isinstance(record.args, dict):
            record.args = {k: _scrub_arg(v) for k, v in record.args.items()}
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 - a broken record is the formatter's problem
            return True
        cleaned = scrub(message)
        if cleaned != message:  # a token hid in a non-string argument (URL objects, exceptions)
            record.msg, record.args = cleaned, None
        return True


def _add(target: logging.Logger | logging.Handler) -> None:
    if not any(isinstance(f, ScrubSecrets) for f in target.filters):
        target.addFilter(ScrubSecrets())


def install() -> None:
    for name in LOGGERS:
        logger = logging.getLogger(name)
        _add(logger)
        for handler in logger.handlers:
            _add(handler)
