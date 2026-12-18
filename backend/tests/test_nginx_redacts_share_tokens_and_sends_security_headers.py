"""Guard (ADR 3 §12, read from the nginx template; no nginx binary needed):

- share tokens are redacted from the access log in every path, under a BASE_PATH and in
  ``/api/share/``, in the path and the query alike;
- every response carries ``nosniff`` and the base policy (``frame-ancestors 'self'``,
  ``object-src 'none'``, ``base-uri 'self'``): server level, and again in every location with an
  ``add_header`` of its own (nginx does not inherit into those);
- draw.io runs under a ``sandbox`` policy;
- request bodies are small by default and larger only on upload routes, agent tools, /mcp and /git/;
  ``/api/auth/`` sits behind ``limit_req``.
"""

import re
from pathlib import Path

import pytest

INFRA = Path(__file__).resolve().parents[2] / "infra"
CONF = (INFRA / "nginx" / "default.conf.template").read_text(encoding="utf-8")
HEADERS = (INFRA / "nginx" / "security-headers.conf").read_text(encoding="utf-8")
INCLUDE = "include /etc/nginx/security-headers.conf;"


def _map(source: str, target: str) -> list[tuple[re.Pattern, str]]:
    block = re.search(r"map \$" + source + r" \$" + target + r" \{(.*?)\n\}", CONF, re.S).group(1)
    rules = []
    for pattern, replacement in re.findall(r'^\s*"~(.*?)"\s+"(.*?)";', block, re.M):
        python = re.compile(pattern.replace("(?<", "(?P<"))
        rules.append((python, re.sub(r"\$\{(\w+)\}", r"\\g<\1>", replacement)))
    assert rules, f"no regex rules in map ${source} ${target}"
    return rules


def _apply(rules: list[tuple[re.Pattern, str]], value: str) -> str:
    for pattern, replacement in rules:  # nginx: the first matching regex wins
        if pattern.search(value):
            return pattern.sub(replacement, value, count=1)
    return value


def logged(uri: str) -> str:
    return _apply(_map("redacted_path", "redacted_uri"), _apply(_map("request_uri", "redacted_path"), uri))


@pytest.mark.parametrize(("uri", "expected"), [
    ("/s/TOKEN", "/s/[redacted]"),
    ("/s/TOKEN/files", "/s/[redacted]/files"),
    ("/paper/s/TOKEN", "/paper/s/[redacted]"),
    ("/git/s/TOKEN/thesis.git/info/refs?service=git-upload-pack",
     "/git/s/[redacted]/thesis.git/info/refs?service=git-upload-pack"),
    ("/apps/paper/git/s/TOKEN/thesis.git/git-upload-pack",
     "/apps/paper/git/s/[redacted]/thesis.git/git-upload-pack"),
    ("/api/share/TOKEN", "/api/share/[redacted]"),
    ("/paper/api/share/TOKEN?x=1", "/paper/api/share/[redacted]?x=1"),
    ("/api/projects/p1/papers/a/pdf?share=TOKEN&v=2", "/api/projects/p1/papers/a/pdf?share=[redacted]&v=2"),
    ("/paper/api/projects/p1/ws/f1?guest=Gast&share=TOKEN",
     "/paper/api/projects/p1/ws/f1?guest=Gast&share=[redacted]"),
    ("/s/TOKEN?share=TOKEN", "/s/[redacted]?share=[redacted]"),
    ("/api/projects/p1/files", "/api/projects/p1/files"),
])
def test_share_tokens_never_reach_the_access_log(uri, expected):
    assert logged(uri) == expected
    assert "TOKEN" not in logged(uri)


_LOCATION = re.compile(r"^[ \t]*location\s+([^{]*)\{", re.M)


def _block_end(conf: str, start: int) -> int:
    depth, at = 1, start
    while depth:
        depth += {"{": 1, "}": -1}.get(conf[at], 0)
        at += 1
    return at


def _locations(conf: str) -> list[tuple[str, str]]:
    """(header, body) of every location block, nested ones included (body without nested blocks)."""
    found = []
    for match in _LOCATION.finditer(conf):
        body = conf[match.end():_block_end(conf, match.end()) - 1]
        found.append((match.group(1).strip(), _outside_locations(body)))
    return found


def _outside_locations(conf: str) -> str:
    """The text with every location block cut out (what applies at this level)."""
    out, at = [], 0
    while match := _LOCATION.search(conf, at):
        out.append(conf[at:match.start()])
        at = _block_end(conf, match.end())
    return "".join(out) + conf[at:]


def test_every_response_gets_nosniff_and_the_base_policy():
    for header in ('add_header X-Content-Type-Options "nosniff" always;',
                   "add_header Content-Security-Policy \"frame-ancestors 'self'; object-src 'none'; "
                   "base-uri 'self'\" always;"):
        assert header in HEADERS
    server = _outside_locations(CONF)
    assert INCLUDE in server, "the server level must include the headers"
    own = [(h, b) for h, b in _locations(CONF) if "add_header" in b]
    assert {h for h, _ in own} >= {"/", "/drawio/", "/assets/", "= /sw.js"}
    for header, body in own:
        assert INCLUDE in body, f"location {header} has add_header but drops the security headers"
    dockerfile = (INFRA / "Dockerfile.frontend").read_text(encoding="utf-8")
    assert "COPY infra/nginx/security-headers.conf /etc/nginx/security-headers.conf" in dockerfile


def test_drawio_runs_in_a_sandbox_that_keeps_only_what_it_needs():
    body = dict(_locations(CONF))["/drawio/"]
    policy = re.search(r'Content-Security-Policy "([^"]*)"', body).group(1)
    sandbox = re.search(r"sandbox ([^;]*)", policy).group(1).split()
    assert {"allow-scripts", "allow-same-origin"} <= set(sandbox)
    assert not {"allow-top-navigation", "allow-forms", "allow-popups-to-escape-sandbox"} & set(sandbox)
    assert "frame-ancestors 'self'" in policy


def test_request_bodies_are_small_except_where_files_arrive():
    server = _outside_locations(CONF)
    assert re.findall(r"client_max_body_size (\S+);", server) == ["8m"]
    sizes = {h: re.findall(r"client_max_body_size (\S+);", b) for h, b in _locations(CONF)}
    upload = next(h for h in sizes if "papers/upload" in h)
    assert "sources/upload" in upload and "files/upload" in upload and sizes[upload] == ["210m"]
    assert sizes["/git/"] == ["512m"] and sizes["/mcp"] == ["50m"] and sizes["/api/v1/agent/"] == ["50m"]
    assert sizes["= /api/projects/import"] == ["4200m"]  # a project archive (docs/develop/project-archive.md)
    raised = {h for h, s in sizes.items() if s}
    assert raised == {upload, "/git/", "/mcp", "/api/v1/agent/", "= /api/projects/import"}


def test_the_auth_routes_are_rate_limited():
    assert re.search(r"limit_req_zone \$binary_remote_addr zone=auth:\S+ rate=\S+;", CONF)
    body = dict(_locations(CONF))["/api/auth/"]
    assert re.search(r"limit_req zone=auth\b", body) and "proxy_pass" in body
