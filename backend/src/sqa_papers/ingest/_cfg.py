"""Read settings without depending on the exact shape of `sqa_papers.config.settings`.

Stream A owns config; until its attribute names are fixed we accept either the env name
(`GROBID_URL`) or its lower-case form; a variable set in the environment wins.
"""

from __future__ import annotations

import os


def setting(name: str, default: str | None = None) -> str | None:
    if name in os.environ:  # the live environment wins (tests, one-off overrides)
        return os.environ[name] or default
    try:
        from sqa_papers.config import settings
    except Exception:  # noqa: BLE001 - config not importable (tests, scripts)
        settings = None
    for attr in (name, name.lower()):
        value = getattr(settings, attr, None) if settings is not None else None
        if value not in (None, ""):
            return str(value)
    return os.environ.get(name, default) or default


def llm_base() -> str:
    base = (setting("LLM_BASE_URL", "https://llm-proxy.sqa.iste.uni-stuttgart.de") or "").rstrip("/")
    return base if base.endswith("/v1") else base + "/v1"


def llm_headers() -> dict[str, str]:
    # LLM_API_KEY_FILE wins over LLM_API_KEY, as in sqa_papers.config; an empty LLM_API_KEY defers too.
    key = (_configured_key() if os.environ.get("LLM_API_KEY_FILE") else None) or setting("LLM_API_KEY") \
        or _configured_key()
    return {"Authorization": f"Bearer {key}"} if key else {}


def _configured_key() -> str | None:
    try:
        from sqa_papers.config import settings
    except Exception:  # noqa: BLE001 - config not importable (tests, scripts)
        return None
    return settings.llm_api_key or None
