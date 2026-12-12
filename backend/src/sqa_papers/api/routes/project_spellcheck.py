"""Spell check for the project editor: the browser sends the words of its prose, the server answers
with the misspelled ones and suggestions (``writing.spelling``). Checking needs the viewer role
(members, share-link guests); adding a word to the project dictionary the editor role."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints

from ... import db
from ...projects import events
from ...writing import spelling
from ...writing.deps import EDITOR, VIEWER, access_errors
from ...writing.project import Who

router = APIRouter(prefix="/projects/{project_id}", tags=["writing"])

Word = Annotated[str, StringConstraints(min_length=1, max_length=spelling.MAX_WORD_LEN,
                                        strip_whitespace=True)]


class SpellRequest(BaseModel):
    lang: Literal["en", "de"]
    words: list[Word] = Field(max_length=spelling.MAX_WORDS)
    suggest: bool = True


class WordBody(BaseModel):
    word: Word


@router.post("/spellcheck")
def spellcheck(body: SpellRequest, who: Who = Depends(VIEWER)) -> dict:
    with access_errors():
        with db.connection() as conn:
            accepted = spelling.project_words(conn, who.project_id)
        misspelled = spelling.check(body.lang, body.words, accepted, body.suggest)
    return {"lang": body.lang, "misspelled": misspelled}


@router.post("/spellcheck/words")
def add_word(body: WordBody, who: Who = Depends(EDITOR)) -> dict:
    with access_errors(), db.connection() as conn:
        words = spelling.add_project_word(conn, who.project_id, body.word)
        events.publish(conn, who.project_id, "project", {"fields": ["settings"]})
    return {"spell_words": words}
