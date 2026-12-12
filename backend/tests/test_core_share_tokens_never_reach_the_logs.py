"""Guard: share tokens, agent tokens and ``?share=`` values are redacted from log records of
uvicorn.access, uvicorn.error (websockets) and everything that reaches the root handlers."""

import logging

from sqa_papers import logscrub

SHARE = "sqa_share_AbCdEfGhIjKl_s3cr3tS3cr3tS3cr3tS3cr3t"
PAT = "sqa_pat_AbCdEfGhIjKl_t0kenT0kenT0kenT0ken00"


def _scrubbed(name: str, msg, args) -> str:
    record = logging.LogRecord(name, logging.INFO, __file__, 1, msg, args, None)
    assert logscrub.ScrubSecrets().filter(record)
    return record.getMessage()


def test_access_log_lines_lose_share_query_values_and_path_tokens():
    pdf = f"/api/projects/p/builds/3/pdf?share={SHARE}&guest=Ann"
    line = _scrubbed("uvicorn.access", '%s - "%s %s HTTP/%s" %d', ("127.0.0.1", "GET", pdf, "1.1", 200))
    assert "s3cr3t" not in line and "share=***&guest=Ann" in line
    git = _scrubbed("uvicorn.access", '%s - "%s %s HTTP/%s" %d',
                    ("127.0.0.1", "GET", f"/git/s/{SHARE}/p.git/info/refs", "1.1", 200))
    assert "s3cr3t" not in git and "/git/s/***/p.git" in git
    opened = _scrubbed("uvicorn.access", '%s - "%s %s HTTP/%s" %d',
                       ("127.0.0.1", "GET", f"/api/share/{SHARE}", "1.1", 200))
    assert opened.endswith('"GET /api/share/sqa_share_AbCdEfGhIjKl_*** HTTP/1.1" 200')


def test_websocket_lines_and_free_text_lose_tokens():
    ws = _scrubbed("uvicorn.error", '%s - "WebSocket %s" [accepted]',
                   ("127.0.0.1:5000", f"/api/projects/p/ws/f?share={SHARE}&guest=x"))
    assert "s3cr3t" not in ws and "share=***" in ws
    free = _scrubbed("sqa_papers.x", f"token {PAT} and {SHARE} used", None)
    assert free == "token sqa_pat_AbCdEfGhIjKl_*** and sqa_share_AbCdEfGhIjKl_*** used"
    hidden = _scrubbed("httpx", "request failed: %s", (ValueError(f"bad url ?share={SHARE}"),))
    assert "s3cr3t" not in hidden


def test_install_puts_the_filter_on_uvicorn_loggers_and_root_handlers():
    handler = logging.StreamHandler()
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        logscrub.install()
        logscrub.install()
        for name in ("uvicorn.access", "uvicorn.error", ""):
            filters = logging.getLogger(name).filters
            assert sum(isinstance(f, logscrub.ScrubSecrets) for f in filters) == 1
        assert any(isinstance(f, logscrub.ScrubSecrets) for f in handler.filters)
    finally:
        root.removeHandler(handler)
