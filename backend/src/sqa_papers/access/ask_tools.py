"""``ask_paper`` / ``ask_status``: an agent asks a question about a paper (:mod:`.ask`).

Answers are not excerpts: they cost no excerpt budget and work when it is used up, so their audit rows
carry 0 ``chars_returned`` (that column is what the budget sums) and the answer's length in ``detail``.
``ASK_PER_HOUR`` per user only keeps one agent from occupying the model server."""

from __future__ import annotations

from .. import db, hourly_limits
from ..config import settings
from . import ask, audit, inline_jobs
from .common import AccessError, Viewer, jsonable
from .resolve import get_paper, require_ready
from .tools import Result, can_see, tool
from .visibility import whole_paper_allowed

ANSWER = "ask_paper:answer"


@tool("ask_paper", "read",
      "Ask a question about one paper in your own words; the server's model reads the paper and answers with "
      "the items it rests on. Works for confidential papers too, always, also when the excerpt budget is "
      "used up: facts, methods, results, comparisons, summaries of any part. Only requests for the text "
      "itself (verbatim, sentence by sentence, translated whole) are refused there. Waits up to ~60 s, "
      "else returns job_id for ask_status.")
def ask_paper(conn, viewer: Viewer, paper: str, question: str) -> Result:
    row = dict(get_paper(conn, viewer, paper))
    file_id = require_ready(row)
    text = question.strip()
    if not text or len(text) > ask.MAX_QUESTION:
        raise AccessError(f"question: 1 to {ask.MAX_QUESTION} characters", "invalid", 422)
    if viewer.external:
        hourly_limits.take(conn, ask.KIND, str(viewer.user_id), settings.ask_per_hour, code="rate_limited",
                           what="Questions about papers")
    whole = whole_paper_allowed(conn, viewer, str(row["id"]))

    def run() -> dict:
        out = ask.ask_or_job(row, file_id, text, whole=whole, user_id=viewer.user_id,
                             project_id=viewer.project_id)
        with db.connection() as later:
            return _hand_out(later, viewer, str(row["id"]), out)

    # The model and the wait run after ``call`` released the connection.
    return Result(jsonable({"paper": row["ref"], "paper_id": row["id"]}), defer=run)


@tool("ask_status", "read", "Answer of an ask_paper question that took longer than the wait.")
def ask_status(conn, viewer: Viewer, job_id: int) -> Result:
    def paper_ok(paper_id: str | None) -> bool:
        return bool(paper_id) and can_see(conn, viewer, {"id": paper_id})

    out = inline_jobs.state(ask.KIND, int(job_id), paper_ok, viewer.user_id)
    return Result(jsonable(_hand_out(conn, viewer, out.get("paper_id"), out)))


def _hand_out(conn, viewer: Viewer, paper_id: str | None, out: dict) -> dict:
    """The answer as the agent gets it, with its audit row (no row, no answer). An answer written while
    the paper was open is not given out once the paper is confidential."""
    out = dict(out)
    unchecked = out.pop("unchecked", False)
    if out.get("status") not in ("done", "refused"):
        return out
    if unchecked and not whole_paper_allowed(conn, viewer, paper_id):
        raise AccessError("The paper became confidential meanwhile; ask again.", "confidential", 409)
    if viewer.external:
        audit.record(conn, viewer, ANSWER, paper_id=paper_id, chars=0, project_id=viewer.project_id,
                     status="ok" if out["status"] == "done" else "reproduction",
                     detail={"job_id": out.get("job_id"), "paper_ref": out.get("paper"),
                             "answer_chars": len(out.get("answer") or ""),
                             "wording_withheld": out.get("wording_withheld", 0)})
    return out
