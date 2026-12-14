"""Optional figure descriptions by a vision model (`LLM_VISION_MODEL`).

The description is stored in `items.data.description` next to the extracted caption;
it never replaces extracted text (the text layer is the truth). Job: `describe_figures`.
The request goes through `llm.vision_completion`, the one path to the vision model (also used by the
checker for image sources), so `LLM_PROVIDER=mock` answers offline.
"""

from __future__ import annotations

import logging

import httpx

from .. import llm, llm_priority
from ._cfg import setting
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
    llm_priority.yield_to_turns()  # background work: a streaming chat turn goes first
    try:
        text = llm.vision_completion(PROMPT.format(caption=caption or "(none)"), png, model=model,
                                     max_tokens=600, timeout=float(setting("LLM_TIMEOUT", "300") or 300))
        return text.strip() or None
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
        log.warning("figure description failed: %s", exc)
        return None
