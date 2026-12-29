"""Guard (ADR 6, Consequences): every review write path records its notifications next to its project
event, and a new review kind must decide its notification kinds. The table below names each producer
and the kinds it records; every kind the schema allows is produced somewhere, and no module of
``writing/`` records notifications without being listed."""

import inspect
import re
from pathlib import Path

from sqa_papers.notify import archive_notice
from sqa_papers.writing import cited_quotes, claims, comments, groups, review, suggestions

PRODUCERS = {
    (comments, "create_thread"): {"comment.thread"},
    (comments, "add_comment"): {"comment.reply"},
    (comments, "edit_comment"): {"comment.mention"},
    (comments, "set_resolved"): {"comment.resolved", "comment.reopened"},
    (suggestions, "create"): {"suggestion.created"},
    (suggestions, "_decide"): {"suggestion.accepted", "suggestion.rejected"},
    (claims, "create"): {"claim.created"},
    (review, "set_review"): {"claim.reviewed"},
    (groups, "sign_off"): {"group.signed_off"},
    (groups, "revoke"): {"group.revoked"},
    (archive_notice, "notify_due"): {"project.auto_archive_soon"},
    (cited_quotes, "_notify"): {"quotes.found"},
}
MIGRATIONS = Path(__file__).resolve().parents[1] / "src/sqa_papers/migrations"
_KIND_CHECK = "CHECK (kind IN ("


def _kinds_in(source: str) -> set[str]:
    found = set(re.findall(r"\"((?:comment|suggestion|claim|group|project|quotes)\.[a-z_]+)\"", source))
    found |= {f"suggestion.{s}" for s in ("accepted", "rejected") if 'f"suggestion.{status}"' in source}
    return found


def test_every_producer_records_its_kinds():
    for (module, name), expected in PRODUCERS.items():
        source = inspect.getsource(getattr(module, name))
        assert "notify" in source or "_notify(" in source, f"{module.__name__}.{name} records nothing"
        assert expected <= _kinds_in(source), f"{module.__name__}.{name} lacks {expected - _kinds_in(source)}"


def test_every_kind_of_the_schema_has_a_producer():
    # The latest migration that (re)states the allowed kinds; other tables have a `kind` too.
    latest = [p for p in sorted(MIGRATIONS.glob("*.sql"))
              if _KIND_CHECK in p.read_text() and "notification_events" in p.read_text()][-1]
    checked = latest.read_text().rsplit(_KIND_CHECK, 1)[1].split("))", 1)[0]
    schema = set(re.findall(r"'([a-z]+\.[a-z_]+)'", checked))
    produced = set().union(*PRODUCERS.values())
    assert schema == produced, f"kinds without a producer: {schema - produced}; unknown: {produced - schema}"


def test_no_unlisted_writing_module_records_notifications():
    listed = {m.__name__ for m, _ in PRODUCERS}
    root = Path(comments.__file__).parent
    for path in root.glob("*.py"):
        if "notify" in path.read_text() and "import record as notify" in path.read_text():
            assert f"sqa_papers.writing.{path.stem}" in listed, f"{path.name} records notifications unlisted"
