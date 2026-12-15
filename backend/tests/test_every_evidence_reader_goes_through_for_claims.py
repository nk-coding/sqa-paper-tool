"""Guard (ADR 2 §4): a claim's evidence is the union of paper items (``claim_evidence``) and source spans
(``claim_source_evidence``), and every reader gets it from ``writing.evidence.for_claims``. Only the
modules listed here may name the tables in SQL, each for a reason that is not "read a claim's
evidence"; a new reader must use ``for_claims`` (or be listed, with its reason, here). Modules that ask
whether a claim has any evidence at all must name both tables."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "sqa_papers"
TABLE = re.compile(r"\b(?:FROM|JOIN|INTO|UPDATE)\s+(claim_evidence|claim_source_evidence)\b")

ALLOWED = {
    "writing/evidence.py": "the paper half of for_claims; attach and detach",
    "sources/evidence.py": "the source half of for_claims; attach and detach",
    "sources/follow.py": "moves source evidence onto a new version",
    "writing/evidence_follow.py": "moves paper evidence onto the new items of a re-analysed file",
    "sources/service.py": "a source's citations (which claims cite it)",
    "writing/review.py": "fingerprint keys (paper keys here, source keys via sources.evidence.keys)",
    "writing/statements.py": "whether any claim with evidence covers a statement",
    "project_papers.py": "per-paper claim counts (paper evidence by nature)",
    "papers.py": "merging duplicate papers rewrites their evidence",
    "projects/copying.py": "copying a project's claims with their paper evidence",
    "sources/copying.py": "copying a project's sources and the source evidence of its copied claims",
    "migrations/022_verification_binds_to_what_was_seen.py": "the frozen pre-022 fingerprint keys",
}
BOTH = {"writing/statements.py"}


def _users() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for path in ROOT.rglob("*.py"):
        found = set(TABLE.findall(path.read_text(encoding="utf-8")))
        if found:
            out[path.relative_to(ROOT).as_posix()] = found
    return out


def test_only_listed_modules_name_the_evidence_tables():
    users = _users()
    assert sorted(set(users) - set(ALLOWED)) == [], "read evidence through writing.evidence.for_claims"
    assert sorted(set(ALLOWED) - set(users)) == [], "drop stale entries from ALLOWED"


def test_any_evidence_checks_count_source_evidence_too():
    users = _users()
    for module in BOTH:
        assert users[module] == {"claim_evidence", "claim_source_evidence"}, module
