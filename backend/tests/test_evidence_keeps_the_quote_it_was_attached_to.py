"""Guard (docs/develop/ingest.md, "Re-analysing a file"): paper evidence stores the text and locator of the
item it was attached to, so a later re-analysis can find the sentence again (migration 029). Rows from
before the column are backfilled from the item their key names, else from the checker's decisive item."""
# ruff: noqa: F811

from pathlib import Path

from db_fixtures import app, temp_db  # noqa: F401
from groups_support import two_claims
from psycopg.types.json import Jsonb
from reanalysis_support import evidence_rows, items_of
from writing_fakes import fakes  # noqa: F401

from sqa_papers import db

MIGRATION = Path(__file__).resolve().parents[1] / "src/sqa_papers/migrations/029_evidence_keeps_its_quote.sql"


def _backfill() -> None:
    """The backfill statements of migration 029, as they ran on the deployment."""
    lines = MIGRATION.read_text().splitlines()
    body = "\n".join(line for line in lines if not line.lstrip().startswith("--"))
    with db.connection() as conn:
        for statement in body.split(";"):
            if statement.strip().startswith("UPDATE"):
                conn.execute(statement)


def test_attaching_stores_the_items_text_and_locator(app, fakes):
    s = two_claims(app, fakes)
    file_id = s["paper"]["current_file_id"]
    item = next(i for i in items_of(file_id) if i["key"] == "s:2")
    (row,) = [r for r in evidence_rows(file_id) if str(r["claim_id"]) == s["a"]]
    assert row["item_key"] == "s:2" and row["state"] == "current"
    assert row["quote"] == item["text"] and row["locator"] == item["locator"]


def test_the_backfill_takes_the_item_first_and_the_decisive_quote_for_keys_that_no_longer_resolve(app, fakes):
    s = two_claims(app, fakes)
    file_id = s["paper"]["current_file_id"]
    decisive = {"paper_id": str(s["paper"]["id"]), "item_key": "s:3", "quote": "What the checker read.",
                "page": 4, "rects": [[1, 2, 3, 4]]}
    with db.connection() as conn:
        conn.execute("UPDATE claim_evidence SET quote = NULL, locator = NULL WHERE file_id = %s", (file_id,))
        conn.execute("UPDATE claims SET check_result = %s WHERE id = %s",
                     (Jsonb({"decisive": decisive}), s["b"]))
        # s:3 no longer resolves
        conn.execute("DELETE FROM items WHERE file_id = %s AND key = 's:3'", (file_id,))
    _backfill()

    rows = {(str(r["claim_id"]), r["item_key"]): r for r in evidence_rows(file_id)}
    resolved = rows[(s["a"], "s:2")]
    assert resolved["quote"].startswith("Attention sentence 2 ") and resolved["locator"]["page"] == 1
    gone = rows[(s["b"], "s:3")]
    assert gone["quote"] == "What the checker read."
    assert gone["locator"] == {"page": 4, "rects": [[1, 2, 3, 4]]}
