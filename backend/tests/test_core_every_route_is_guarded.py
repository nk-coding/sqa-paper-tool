"""Closed by default: every API route depends on an auth gate; only listed paths are public."""

from sqa_papers.api.app import api_routes, create_app
from sqa_papers.auth.deps import public

PUBLIC_PATHS = {"/api/health", "/api/auth/login", "/api/auth/logout", "/api/auth/config",
                "/api/auth/oidc/login", "/api/auth/oidc/callback",
                "/api/git/signin/token",  # a credential helper's one-time code + PKCE verifier (ADR 13)
                "/api/notify/unsubscribe"}  # signed one-click unsubscribe from notification mails (ADR 6)


def _gates(dependant) -> list:
    found = []
    for dep in dependant.dependencies:
        if getattr(dep.call, "__auth_gate__", False):
            found.append(dep.call)
        found.extend(_gates(dep))
    return found


def test_every_route_has_an_auth_gate():
    app = create_app(with_mcp=False)
    unguarded, wrongly_public = [], []
    routes = api_routes(app)
    assert len(routes) > 5, "route discovery found (almost) nothing"
    for route in routes:
        if not route.path.startswith(("/api/", "/git/")):
            continue
        if route.path in ("/api/openapi.json", "/api/docs"):
            continue
        gates = _gates(route.dependant)
        if not gates:
            unguarded.append(f"{sorted(route.methods)} {route.path}")
        elif all(g is public for g in gates) and route.path not in PUBLIC_PATHS:
            wrongly_public.append(f"{sorted(route.methods)} {route.path}")
    assert not unguarded, f"routes without auth gate: {unguarded}"
    assert not wrongly_public, f"routes marked public but not allow-listed: {wrongly_public}"


def test_the_core_routes_are_mounted():
    paths = {r.path for r in api_routes(create_app(with_mcp=False))}
    for p in ("/api/health", "/api/auth/login", "/api/auth/me", "/api/users", "/api/tokens",
              "/api/git/tokens", "/api/git/setup", "/api/git/signin/decide",
              "/api/projects/{project_id}/tokens", "/api/projects/{project_id}/tokens/{token_id}/calls"):
        assert p in paths


def test_the_git_smart_http_routes_are_mounted_and_guarded():
    paths = {r.path for r in api_routes(create_app(with_mcp=False))}
    git_paths = [p for p in paths if p.startswith("/git/")]
    assert git_paths, "the /git smart HTTP routes are not mounted (root_router)"
