"""Optional figure descriptions by a vision model (`LLM_VISION_MODEL`).

The description is stored in `items.data.description` next to the extracted caption;
it never replaces extracted text (the text layer is the truth). Job: `describe_figures`.
"""

from __future__ import annotations

import base64
import logging

import httpx

from .. import llm_priority, llm_trace
from ..llm import NO_THINKING_BODY, post_with_retries
from ._cfg import llm_base, llm_headers, setting
from .textlayer import render_crop

log = logging.getLogger(__name__)

PROMPT = (
    "Describe this figure from a scientific paper for someone who cannot see it. "
    "State the chart type, axes and units, the compared series or components, and the main "
    "quantitative finding visible in the figure. Do not guess values you cannot read. "
    "Caption: {caption}"
)


def describe(pdf_path, page: int, rect, caption: str) -> str | None:
    model = setting("LLM_VISION_MODEL")
    if not model:
        return None
    png = render_crop(pdf_path, page, rect, dpi=120)
    body = {
        "model": model,
        "max_tokens": 600,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": PROMPT.format(caption=caption or "(none)")},
                    {
                        "type": "image_url",
                        "image_url": {"url": "data:image/png;base64," + base64.b64encode(png).decode()},
                    },
                ],
            }
        ],
        **NO_THINKING_BODY,
    }
    llm_priority.yield_to_turns()  # background work: a streaming chat turn goes first
    llm_trace.record("vision", model)
    try:
        resp = post_with_retries(
            f"{llm_base()}/chat/completions",
            json=body,
            headers=llm_headers(),
            timeout=float(setting("LLM_TIMEOUT", "300") or 300),
        )
        resp.raise_for_status()
        return (resp.json()["choices"][0]["message"].get("content") or "").strip() or None
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
        log.warning("figure description failed: %s", exc)
        return None
