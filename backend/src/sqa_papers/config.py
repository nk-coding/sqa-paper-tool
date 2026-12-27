"""Environment configuration.

Values come from the process environment; a ``.env`` file in ``backend/`` or the repo root
is loaded first without overriding variables already set in the shell. ``settings`` is
built once at import; tests may call ``load_settings()`` to rebuild it.
"""

from __future__ import annotations

import ipaddress
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent
DEFAULT_PEPPER = "dev-pepper-change-me"  # development only; production refuses it (secret_problems)


def _load_dotenv(*paths: Path) -> None:
    """Load KEY=VALUE lines into os.environ; shell values (and earlier files) win."""
    for path in paths:
        if not path.is_file():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[7:].lstrip()
            key, _, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            elif " #" in value:
                value = value.split(" #", 1)[0].rstrip()
            if key:
                os.environ.setdefault(key, value)


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def _secret(name: str) -> str:
    """``NAME``, or the contents of the file named by ``NAME_FILE`` (a mounted Secret, a key file on
    disk), which wins when set: the secret then never has to be copied into ``.env`` or the shell."""
    path = _env(f"{name}_FILE").strip()
    if not path:
        return _env(name)
    try:
        return Path(path).expanduser().read_text(encoding="utf-8").strip()
    except OSError as exc:  # fail loudly: a missing key must not silently fall back to no key
        raise RuntimeError(f"{name}_FILE points to an unreadable file: {exc.strerror}") from None


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _llm_base(raw: str) -> str:
    base = raw.rstrip("/")
    return base if base.endswith("/v1") else base + "/v1"


@dataclass(frozen=True)
class Settings:
    database_url: str
    data_dir: Path
    host: str
    port: int
    public_base_url: str
    session_cookie: str
    session_days: int
    secret_pepper: str
    cookie_secure: bool
    admin_username: str
    admin_password: str
    grobid_url: str
    llm_provider: str
    llm_base_url: str
    embed_base_url: str
    llm_api_key: str
    llm_model: str
    llm_fast_model: str
    llm_vision_model: str
    embed_model: str
    rerank_model: str
    llm_timeout: int
    metadata_lookups: bool
    metadata_mailto: str
    openalex_api_key: str
    external_max_sentences: int
    external_max_chars: int
    external_budget_chars_per_paper: int
    verify_wait_seconds: int
    verify_per_hour: int
    ask_per_hour: int
    ask_whole_chars: int  # ask_paper reads a paper up to this length in one request
    max_tokens_per_user: int
    login_attempts_per_15min: int
    # Chat (ADR 3 §12): models a turn may pick besides LLM_MODEL, and per-user turn limits.
    chat_models: tuple[str, ...]
    chat_turns_per_hour: int
    chat_concurrent_turns: int
    trusted_proxies: tuple[str, ...]  # proxies whose X-Forwarded-For names the client (IPs/CIDRs)
    # LaTeX compile service (stream C): internal URL, seconds per build, largest project.
    compiler_url: str
    compile_timeout: int
    compile_max_project_mb: int
    # Position builds after a build with a PDF (builds/positions.py): on/off, most markers per build.
    pdf_positions: bool
    pdf_positions_max_markers: int
    # Storage and git quotas (docs/develop/data-model.md, git-bridge.md): project, repository, push.
    project_max_mb: int
    project_max_files: int
    git_repo_max_mb: int
    git_push_max_mb: int
    blob_gc_grace_hours: int
    # Project archives (ADR 8, projects/archive): hours an export or upload is kept, largest upload in MB.
    archive_keep_hours: int
    import_max_mb: int
    # Web link sources (ADR 2 §9, sources/fetch.py): admin switch, host patterns, ports, egress proxy.
    sources_web_fetch: bool
    sources_fetch_allow: tuple[str, ...]
    sources_fetch_deny: tuple[str, ...]
    sources_fetch_ports: tuple[int, ...]
    sources_fetch_proxy: str
    # Hunspell dictionaries for the editor's spell check (first folder holding a language wins).
    spell_dict_dirs: tuple[Path, ...]
    # Transport policy and sign-in (docs/develop/auth.md); checked by ``transport_problems``.
    app_env: str                  # production | development | test
    allow_insecure_http: bool     # HTTP only with app_env development|test and this switch
    cookie_secure_env: str        # raw COOKIE_SECURE ("" = derived), production rejects false
    auth_mode: str                # local | oidc | both
    emergency_local_admin: bool   # oidc mode: local sign-in for local admin accounts only
    oidc_issuer: str
    oidc_client_id: str
    oidc_client_secret: str
    oidc_redirect_uri: str
    oidc_scopes: str
    oidc_groups_claim: str
    oidc_admin_group: str
    oidc_userinfo: bool           # merge the userinfo endpoint's claims into the ID token's
    oidc_logout: bool             # RP-initiated logout at the provider's end_session_endpoint
    # Notifications (ADR 6, docs/develop/notifications.md): external channels, both off by default.
    notify_mail_enabled: bool
    notify_rocketchat_enabled: bool
    smtp_host: str                # the relay; empty = no mail server (only the log transport in dev/test)
    smtp_port: int
    smtp_tls: str                 # starttls | ssl | none
    smtp_username: str            # empty = no login
    smtp_password: str
    notify_mail_from: str
    rocketchat_url: str           # empty = no Rocket.Chat server
    rocketchat_bot_user_id: str
    rocketchat_bot_token: str

    @property
    def insecure_http_allowed(self) -> bool:
        return self.app_env in ("development", "test") and self.allow_insecure_http

    @property
    def base_path(self) -> str:
        """The path prefix the app is served under, from PUBLIC_BASE_URL: "" at the root of its host,
        e.g. "/paper" for http://<ip>/paper (redirects, cookie paths and server-made URLs carry it)."""
        return urlsplit(self.public_base_url).path.rstrip("/")

    @property
    def oidc_enabled(self) -> bool:
        return self.auth_mode in ("oidc", "both")

    @property
    def local_login_enabled(self) -> bool:
        """Every local account may sign in (``emergency_local_admin`` alone admits only admins)."""
        return self.auth_mode in ("local", "both")

    @property
    def blob_dir(self) -> Path:
        return self.data_dir / "blobs"

    @property
    def crops_dir(self) -> Path:
        return self.data_dir / "crops"


def load_settings() -> Settings:
    _public_base = _env("PUBLIC_BASE_URL", "http://localhost:5173").rstrip("/")
    return Settings(
        database_url=_env("DATABASE_URL", "postgresql://papers:papers@localhost:5432/papers"),
        data_dir=Path(_env("DATA_DIR", str(REPO_DIR / "data"))).resolve(),
        host=_env("HOST", "127.0.0.1"),
        port=_int("PORT", 8050),
        public_base_url=_public_base,
        session_cookie=_env("SESSION_COOKIE", "sqa_session"),
        session_days=_int("SESSION_DAYS", 14),
        secret_pepper=_env("SECRET_PEPPER", DEFAULT_PEPPER),
        # Secure cookies whenever the public URL is https (always in production), unless overridden.
        cookie_secure=_app_env() == "production"
        or _bool("COOKIE_SECURE", _public_base.startswith("https://")),
        admin_username=_env("ADMIN_USERNAME"),
        admin_password=_env("ADMIN_PASSWORD"),
        grobid_url=_env("GROBID_URL", "http://localhost:8070").rstrip("/"),
        llm_provider=_env("LLM_PROVIDER", "mock").lower(),
        llm_base_url=_llm_base(_env("LLM_BASE_URL", "https://llm-proxy.sqa.iste.uni-stuttgart.de")),
        # Usually the same endpoint; a server that serves one model family per path (a GPU
        # orchestrator with /proxy/<service>/v1) needs the embedding model addressed separately.
        embed_base_url=_llm_base(_env("EMBED_BASE_URL")
                                 or _env("LLM_BASE_URL", "https://llm-proxy.sqa.iste.uni-stuttgart.de")),
        llm_api_key=_secret("LLM_API_KEY"),
        llm_model=_env("LLM_MODEL", "qwen4-35b-a3b"),
        llm_fast_model=_env("LLM_FAST_MODEL", "qwen4-35b-a3b"),
        llm_vision_model=_env("LLM_VISION_MODEL"),
        embed_model=_env("EMBED_MODEL"),
        rerank_model=_env("RERANK_MODEL"),
        llm_timeout=_int("LLM_TIMEOUT", 300),
        metadata_lookups=_bool("METADATA_LOOKUPS", True),
        metadata_mailto=_env("METADATA_MAILTO"),
        openalex_api_key=_env("OPENALEX_API_KEY"),
        external_max_sentences=_int("EXTERNAL_MAX_SENTENCES", 10),
        external_max_chars=_int("EXTERNAL_MAX_CHARS", 4000),
        external_budget_chars_per_paper=_int("EXTERNAL_BUDGET_CHARS_PER_PAPER", 20000),
        verify_wait_seconds=_int("VERIFY_WAIT_SECONDS", 60),
        verify_per_hour=_int("VERIFY_PER_HOUR", 60),
        ask_per_hour=_int("ASK_PER_HOUR", 60),
        ask_whole_chars=_int("ASK_WHOLE_CHARS", 40000),
        max_tokens_per_user=_int("MAX_TOKENS_PER_USER", 10),
        login_attempts_per_15min=_int("LOGIN_ATTEMPTS_PER_15MIN", 10),
        chat_models=tuple(m.strip() for m in _env("LLM_CHAT_MODELS").split(",") if m.strip()),
        chat_turns_per_hour=_int("CHAT_TURNS_PER_HOUR", 60),
        chat_concurrent_turns=_int("CHAT_CONCURRENT_TURNS", 2),
        trusted_proxies=_networks("TRUSTED_PROXIES"),
        compiler_url=_env("COMPILER_URL", "http://localhost:8060").rstrip("/"),
        compile_timeout=_int("COMPILE_TIMEOUT", 90),
        compile_max_project_mb=_int("COMPILE_MAX_PROJECT_MB", 200),
        pdf_positions=_bool("PDF_POSITIONS", True),
        pdf_positions_max_markers=_int("PDF_POSITIONS_MAX_MARKERS", 20000),
        spell_dict_dirs=_spell_dirs(),
        **_quota_settings(),
        **_fetch_settings(),
        **_auth_settings(_public_base),
        **_notify_settings(),
    )


def _quota_settings() -> dict:
    return {
        "project_max_mb": _int("PROJECT_MAX_MB", 2048),
        "project_max_files": _int("PROJECT_MAX_FILES", 20000),
        "git_repo_max_mb": _int("GIT_REPO_MAX_MB", 1024),
        "git_push_max_mb": _int("GIT_PUSH_MAX_MB", 200),
        "blob_gc_grace_hours": _int("BLOB_GC_GRACE_HOURS", 24),
        "archive_keep_hours": _int("ARCHIVE_KEEP_HOURS", 24),
        "import_max_mb": _int("IMPORT_MAX_MB", 4096),
    }


def _notify_settings() -> dict:
    """Notifications (ADR 6 §8): switches and servers for everyone, credentials needed by the worker only."""
    return {"notify_mail_enabled": _bool("NOTIFY_MAIL_ENABLED", False),
            "notify_rocketchat_enabled": _bool("NOTIFY_ROCKETCHAT_ENABLED", False),
            "smtp_host": _env("SMTP_HOST").strip(),
            "smtp_port": _int("SMTP_PORT", 587),
            "smtp_tls": _env("SMTP_TLS", "starttls").strip().lower() or "starttls",
            "smtp_username": _env("SMTP_USERNAME").strip(),
            "smtp_password": _secret("SMTP_PASSWORD"),
            "notify_mail_from": _env("NOTIFY_MAIL_FROM").strip(),
            "rocketchat_url": _env("ROCKETCHAT_URL").strip().rstrip("/"),
            "rocketchat_bot_user_id": _env("ROCKETCHAT_BOT_USER_ID").strip(),
            "rocketchat_bot_token": _secret("ROCKETCHAT_BOT_TOKEN").strip()}


def _patterns(name: str) -> tuple[str, ...]:
    return tuple(p.strip().lower() for p in _env(name).replace(" ", ",").split(",") if p.strip())


def _networks(name: str) -> tuple[str, ...]:
    """IP addresses or CIDR ranges, comma or space separated; a malformed entry stops the start."""
    out = []
    for raw in _env(name).replace(",", " ").split():
        try:
            out.append(str(ipaddress.ip_network(raw, strict=False)))
        except ValueError:
            raise RuntimeError(f"{name}: {raw!r} is not an IP address or CIDR range") from None
    return tuple(out)


def _fetch_settings() -> dict:
    extra = {int(p) for p in _env("SOURCES_FETCH_PORTS").replace(" ", ",").split(",") if p.strip().isdigit()}
    return {"sources_web_fetch": _bool("SOURCES_WEB_FETCH", True),
            "sources_fetch_allow": _patterns("SOURCES_FETCH_ALLOW"),
            "sources_fetch_deny": _patterns("SOURCES_FETCH_DENY"),
            "sources_fetch_ports": tuple(sorted({80, 443} | extra)),  # widens, never narrows
            "sources_fetch_proxy": _env("SOURCES_FETCH_PROXY").strip()}


def _app_env() -> str:
    return _env("APP_ENV", "production").strip().lower()


def _auth_settings(public_base: str) -> dict:
    return {
        "app_env": _app_env(),
        "allow_insecure_http": _bool("ALLOW_INSECURE_HTTP", False),
        "cookie_secure_env": _env("COOKIE_SECURE").strip().lower(),
        "auth_mode": _env("AUTH_MODE", "local").strip().lower(),
        "emergency_local_admin": _bool("EMERGENCY_LOCAL_ADMIN", False),
        "oidc_issuer": _env("OIDC_ISSUER").strip().rstrip("/"),
        "oidc_client_id": _env("OIDC_CLIENT_ID").strip(),
        "oidc_client_secret": _env("OIDC_CLIENT_SECRET"),
        "oidc_redirect_uri": _env("OIDC_REDIRECT_URI").strip() or f"{public_base}/api/auth/oidc/callback",
        "oidc_scopes": " ".join(_env("OIDC_SCOPES", "openid profile email").split()),
        "oidc_groups_claim": _env("OIDC_GROUPS_CLAIM", "groups").strip(),
        "oidc_admin_group": _env("OIDC_ADMIN_GROUP").strip(),
        "oidc_userinfo": _bool("OIDC_USERINFO", False),
        "oidc_logout": _bool("OIDC_LOGOUT", False),
    }


def _http_url(url: str) -> bool:
    return url.lower().startswith("http://")


def transport_problems(s: Settings) -> list[str]:
    """Why these settings must not serve (empty = fine). Fail closed, as llm-proxy ADR-0025:
    HTTP for credential-bearing URLs only with APP_ENV development|test plus ALLOW_INSECURE_HTTP."""
    problems: list[str] = []
    if s.app_env not in ("production", "development", "test"):
        problems.append(f"APP_ENV must be production, development or test, not {s.app_env!r}")
    if s.auth_mode not in ("local", "oidc", "both"):
        problems.append(f"AUTH_MODE must be local, oidc or both, not {s.auth_mode!r}")
    if s.app_env == "production":
        if s.allow_insecure_http:
            problems.append("ALLOW_INSECURE_HTTP=true is refused with APP_ENV=production")
        if s.cookie_secure_env in ("0", "false", "no", "off"):
            problems.append("COOKIE_SECURE=false is refused with APP_ENV=production")
    insecure = "needs https (or APP_ENV=development|test with ALLOW_INSECURE_HTTP=true)"
    if _http_url(s.public_base_url) and not s.insecure_http_allowed:
        problems.append(f"PUBLIC_BASE_URL {insecure}")
    if not _BASE_PATH.fullmatch(s.base_path):
        problems.append(f"PUBLIC_BASE_URL's path {s.base_path!r} must be empty or /segment[/segment…]"
                        " (letters, digits, . _ ~ -), without query or fragment")
    elif urlsplit(s.public_base_url).query or urlsplit(s.public_base_url).fragment:
        problems.append("PUBLIC_BASE_URL must not carry a query or fragment")
    if s.oidc_enabled:
        problems += _oidc_problems(s, insecure)
    return problems + _notify_problems(s)


def _notify_problems(s: Settings) -> list[str]:
    """A switched-on channel with a server must name it completely (the worker would only fail later)."""
    problems = []
    if s.smtp_tls not in ("starttls", "ssl", "none"):
        problems.append(f"SMTP_TLS must be starttls, ssl or none, not {s.smtp_tls!r}")
    if s.notify_mail_enabled and s.smtp_host and not s.notify_mail_from:
        problems.append("NOTIFY_MAIL_FROM is required when mail notifications have an SMTP_HOST")
    if s.notify_rocketchat_enabled and s.rocketchat_url and not s.rocketchat_url.lower().startswith(
            ("https://", "http://")):
        problems.append("ROCKETCHAT_URL must be an absolute http(s) URL")
    return problems


_BASE_PATH = re.compile(r"(/[A-Za-z0-9._~-]+)*")


def secret_problems(s: Settings) -> list[str]:
    """Production refuses an empty or default ``SECRET_PEPPER``: password and token hashes and the
    OIDC state-cookie key would be computable from the source."""
    if s.app_env == "production" and s.secret_pepper.strip() in ("", DEFAULT_PEPPER):
        return ["SECRET_PEPPER must be set to a long random value with APP_ENV=production"]
    return []


def _oidc_problems(s: Settings, insecure: str) -> list[str]:
    problems = [f"{name} is required with AUTH_MODE={s.auth_mode}" for name, value in (
        ("OIDC_ISSUER", s.oidc_issuer), ("OIDC_CLIENT_ID", s.oidc_client_id),
        ("OIDC_CLIENT_SECRET", s.oidc_client_secret)) if not value]
    for name, url in (("OIDC_ISSUER", s.oidc_issuer), ("OIDC_REDIRECT_URI", s.oidc_redirect_uri)):
        if url and not url.lower().startswith(("https://", "http://")):
            problems.append(f"{name} must be an absolute http(s) URL")
        elif _http_url(url) and not s.insecure_http_allowed:
            problems.append(f"{name} {insecure}")
    if "openid" not in s.oidc_scopes.split():
        problems.append("OIDC_SCOPES must contain openid")
    return problems


def _spell_dirs() -> tuple[Path, ...]:
    raw = _env("SPELL_DICT_DIRS")
    if raw:
        return tuple(Path(p) for p in raw.split(os.pathsep) if p)
    data = Path(_env("DATA_DIR", str(REPO_DIR / "data"))).resolve()
    return (data / "hunspell", Path("/usr/share/hunspell"))


_load_dotenv(BACKEND_DIR / ".env", REPO_DIR / ".env")
settings = load_settings()
