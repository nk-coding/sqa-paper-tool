"""Guard (docs/develop/ingest.md, "When GROBID is unreachable"): an unreachable GROBID (refused, gone
mid-request, busy) is usually back within a minute, so an ingest job fails and is retried with backoff
instead of degrading at once, and the paper waits as it is (not ``failed``); only the job's last attempt
waits for GROBID and then analyses without it. GROBID answering with an error or timing out on a PDF is
not retried: that PDF degrades at once. The warning says which of the two happened."""
# ruff: noqa: F811

import httpx
import pytest
from db_fixtures import ready_paper, temp_db  # noqa: F401
from reanalysis_support import analysis

from sqa_papers import db, jobs, worker
from sqa_papers.ingest import grobid, handlers, pipeline

PDF = "unused.pdf"


def _pdf(tmp_path):
    path = tmp_path / "paper.pdf"
    path.write_bytes(b"%PDF-1.4")
    return path


def _answer(monkeypatch, outcome):
    """GROBID's HTTP answer (a status code) or the transport error ``httpx.post`` raises."""
    def post(*_a, **_k):
        if isinstance(outcome, Exception):
            raise outcome
        return httpx.Response(outcome, text="<TEI/>")

    monkeypatch.setattr(grobid.httpx, "post", post)


@pytest.mark.parametrize("outcome", [httpx.ConnectError("refused"), httpx.ConnectTimeout("connect"),
                                     httpx.RemoteProtocolError("Server disconnected"),
                                     503])
def test_refused_gone_mid_request_or_busy_is_unreachable(monkeypatch, tmp_path, outcome):
    _answer(monkeypatch, outcome)
    with pytest.raises(grobid.GrobidUnavailable):
        grobid.process_fulltext(_pdf(tmp_path), "http://grobid:8070")


@pytest.mark.parametrize("outcome", [500, httpx.ReadTimeout("read")])
def test_an_error_answer_or_a_timeout_is_a_failure_of_this_pdf(monkeypatch, tmp_path, outcome):
    _answer(monkeypatch, outcome)
    with pytest.raises(grobid.GrobidFailed):
        grobid.process_fulltext(_pdf(tmp_path), "http://grobid:8070")


def _tei_calls(monkeypatch, *outcomes):
    """``pipeline._tei`` answers ``outcomes`` in turn (an exception is raised); returns the call list."""
    calls: list[int] = []

    def tei(_pdf, _url):
        calls.append(1)
        out = outcomes[len(calls) - 1]
        if isinstance(out, Exception):
            raise out
        return out

    monkeypatch.setattr(pipeline, "_tei", tei)
    return calls


def test_with_retry_an_unreachable_grobid_raises_for_the_job_to_run_again(monkeypatch):
    _tei_calls(monkeypatch, grobid.GrobidUnavailable("not reachable"))
    with pytest.raises(grobid.GrobidUnavailable):
        pipeline.run_grobid(grobid.Path(PDF), [], retry=True)


def test_without_retry_it_waits_for_grobid_and_asks_once_more(monkeypatch):
    tei = object()
    calls = _tei_calls(monkeypatch, grobid.GrobidUnavailable("not reachable"), tei)
    waited: list[float] = []
    monkeypatch.setattr(grobid, "wait_until_alive", lambda _url, seconds: waited.append(seconds) or True)
    warnings: list[str] = []
    assert pipeline.run_grobid(grobid.Path(PDF), warnings, wait=180) is tei
    assert waited == [180] and len(calls) == 2 and warnings == []


def test_a_grobid_that_stays_away_degrades_with_an_unreachable_warning(monkeypatch):
    _tei_calls(monkeypatch, grobid.GrobidUnavailable("GROBID not reachable at http://grobid:8070"))
    monkeypatch.setattr(grobid, "wait_until_alive", lambda _url, _seconds: False)
    warnings: list[str] = []
    assert pipeline.run_grobid(grobid.Path(PDF), warnings, wait=180) is None
    assert warnings == ["grobid: unreachable: GROBID not reachable at http://grobid:8070"]


def test_a_pdf_grobid_cannot_read_degrades_at_once_even_with_retry(monkeypatch):
    calls = _tei_calls(monkeypatch, grobid.GrobidFailed("GROBID failed with 500: pdfalto"))
    warnings: list[str] = []
    assert pipeline.run_grobid(grobid.Path(PDF), warnings, retry=True, wait=180) is None
    assert len(calls) == 1 and warnings == ["grobid: failed: GROBID failed with 500: pdfalto"]


def _paper_and_file(paper_id, file_id) -> tuple[str, str]:
    with db.connection() as conn:
        p = conn.execute("SELECT state FROM papers WHERE id = %s", (paper_id,)).fetchone()
        f = conn.execute("SELECT status FROM paper_files WHERE id = %s", (file_id,)).fetchone()
    return p["state"], f["status"]


def _fresh_upload() -> dict:
    """A paper whose only file waits for its first analysis."""
    paper = ready_paper(sentences=0)
    with db.connection() as conn:
        conn.execute("DELETE FROM items WHERE file_id = %s", (paper["current_file_id"],))
        conn.execute("UPDATE papers SET state = 'pdf_uploaded' WHERE id = %s", (paper["id"],))
        conn.execute("UPDATE paper_files SET status = 'queued' WHERE id = %s", (paper["current_file_id"],))
    return paper


def test_before_the_last_attempt_the_job_fails_and_the_paper_waits_as_it_is(temp_db, monkeypatch):
    paper = _fresh_upload()
    seen: list[dict] = []

    def unreachable(_path, **kw):
        seen.append(kw)
        raise grobid.GrobidUnavailable("GROBID not reachable")

    monkeypatch.setattr(pipeline, "analyse", unreachable)
    with jobs.attempt(1), pytest.raises(grobid.GrobidUnavailable):
        handlers.ingest_file({"file_id": str(paper["current_file_id"])})
    assert seen == [{"grobid_retry": True, "grobid_wait": handlers.GROBID_WAIT}]
    assert _paper_and_file(paper["id"], paper["current_file_id"]) == ("processing", "processing")


def test_the_last_attempt_waits_for_grobid_and_then_analyses_without_it(temp_db, monkeypatch):
    paper = _fresh_upload()
    seen: list[dict] = []

    def without_grobid(_path, **kw):
        seen.append(kw)
        done = analysis(["One sentence."])
        done.sources, done.warnings = ["pdfium"], ["grobid: unreachable: GROBID not reachable"]
        return done

    monkeypatch.setattr(pipeline, "analyse", without_grobid)
    with jobs.attempt(jobs.MAX_ATTEMPTS):
        handlers.ingest_file({"file_id": str(paper["current_file_id"])})
    assert seen == [{"grobid_retry": False, "grobid_wait": handlers.GROBID_WAIT}]
    assert _paper_and_file(paper["id"], paper["current_file_id"]) == ("ready", "ready")


def test_the_worker_tells_a_job_which_attempt_it_is_on(temp_db, monkeypatch):
    monkeypatch.setattr(worker, "_GROUP", worker._ModelGroup())
    seen: list[bool] = []

    def flaky(_payload):
        seen.append(jobs.last_attempt())
        raise RuntimeError("again")

    jobs.handler("t_attempt_flaky")(flaky)
    with db.connection() as conn:
        conn.execute("DELETE FROM jobs WHERE kind = 't_attempt_flaky'")
    job_id = jobs.enqueue("t_attempt_flaky")
    for _ in range(jobs.MAX_ATTEMPTS):
        with db.connection() as conn:  # skip the backoff
            conn.execute("UPDATE jobs SET run_after = now() WHERE id = %s", (job_id,))
        assert worker.run_one(["t_attempt_flaky"])
    assert seen == [False] * (jobs.MAX_ATTEMPTS - 1) + [True]
    assert jobs.last_attempt(), "outside a worker job nothing retries"
