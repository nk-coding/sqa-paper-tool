"""Guard: the live generated sqa-refs.bib lists confidential papers, so share-link guests and agent
tokens are refused its websocket room (they read the filtered copy from the raw route); members
still join it, and other generated or normal files are unaffected."""

from types import SimpleNamespace

from sqa_papers.api.routes.ydoc_ws import _hidden_from
from sqa_papers.writing.project import BIB_GENERATED

BIB = {"generated": BIB_GENERATED}
TEX = {"generated": None}


def _viewer(user=True, token_id=None, share_link_id=None):
    return SimpleNamespace(project_id="p", role="editor", user=SimpleNamespace(id="u") if user else None,
                           token_id=token_id, share_link_id=share_link_id, guest_name=None)


def test_a_share_link_guest_cannot_join_the_live_bibliography():
    assert _hidden_from(_viewer(user=False, share_link_id="l"), BIB)


def test_an_agent_token_cannot_join_the_live_bibliography():
    assert _hidden_from(_viewer(token_id="t"), BIB)


def test_members_join_the_live_bibliography_and_guests_join_normal_files():
    assert not _hidden_from(_viewer(), BIB)
    assert not _hidden_from(_viewer(user=False, share_link_id="l"), TEX)
