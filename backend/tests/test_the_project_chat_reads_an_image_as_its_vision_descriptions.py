"""Guard (ADR 2 stream S3, chat decision 2026-12-14): the project chat reads an image source too. An
image has no text layer, so ``read_source`` gives the region's label and what vision models said about
it (``source_vision``), or says that a person or the vision judge checks it; the span is registered
under its ``src:…#rect:…`` address like any source span. The chat never gets pixels."""
# ruff: noqa: F811

from db_fixtures import app, override, temp_db  # noqa: F401
from images_support import LEFT, RIGHT, image_claim, picture, setup, upload_image
from writing_fakes import fakes  # noqa: F401

from sqa_papers.chat import project_tools
from sqa_papers.chat import scope as S
from sqa_papers.chat import sources as registry
from sqa_papers.chat.tools import ToolContext, dispatch
from sqa_papers.writing import link_check


def test_the_chat_reads_an_image_region_as_its_stored_descriptions(app, fakes):
    s = setup(app, fakes)
    key = upload_image(s["member"], s["pid"], picture()).json()["key"]
    with override(llm_vision_model="vlm-test"):
        link_check.check_claim(s["pid"], image_claim(s, f"src:{key}#{LEFT}"))
    ctx = ToolContext(scope=S.Scope("project"), chat_id=None, owner_id=str(s["owner"]["id"]), lang="en",
                      reg=registry.new(), project_id=s["pid"], manuscript=True)
    names = project_tools.tool_names(True)
    described = dispatch(ctx, "read_source", {"source": key, "selector": LEFT}, names)
    assert described.ok and "(vision model vlm-test)" in described.text and "mostly red" in described.text
    blank = dispatch(ctx, "read_source", {"source": key, "selector": RIGHT}, names)
    assert blank.ok and "no text layer" in blank.text and "base64" not in blank.text
    addresses = [x["address"] for x in registry.items(ctx.reg)]
    assert any(a.startswith(f"src:{key}@") and a.endswith(f"#{LEFT}") for a in addresses)
