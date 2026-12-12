"""Guard: anchor positions written by the server are Yjs RelativePositions and vice versa.

Runs the real ``yjs`` from ``frontend/node_modules`` (skips without node or yjs). Both sides
resolve every offset of a document edited by two clients (with deletions and non-ASCII
text) and must agree in both directions.
"""

from __future__ import annotations

import base64
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from pycrdt import Doc, Text

from sqa_papers.ydocs import positions

YJS = Path(__file__).resolve().parents[2] / "frontend" / "node_modules" / "yjs"

NODE_SCRIPT = r"""
const Y = require(process.argv[1]);
const p = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const doc = new Y.Doc(); Y.applyUpdate(doc, Buffer.from(p.update, 'base64'));
const t = doc.getText('content');
const resolve = (b64) => {
  const rel = Y.decodeRelativePosition(Buffer.from(b64, 'base64'));
  const abs = Y.createAbsolutePositionFromRelativePosition(rel, doc);
  return abs ? abs.index : null;
};
const own = [];
for (let i = 0; i <= t.length; i++) for (const a of [0, -1]) {
  const rel = Y.createRelativePositionFromTypeIndex(t, i, a);
  own.push({i, a, b64: Buffer.from(Y.encodeRelativePosition(rel)).toString('base64')});
}
console.log(JSON.stringify({text: t.toString(), theirs: p.rels.map(resolve), own}));
"""


def _edited_doc() -> bytes:
    a, b = Doc(), Doc()
    ta, tb = a.get("content", type=Text), b.get("content", type=Text)
    ta += "Grüße aus Köln: 漢字 und Straße.\nZweite Zeile."
    b.apply_update(a.get_update())
    ta.insert(len("Grüße".encode()), " herzlich")
    del tb[len("Grüße aus ".encode()):len("Grüße aus Köln".encode())]
    tb.insert(len("Grüße aus ".encode()), "Zürich")
    a.apply_update(b.get_update())
    b.apply_update(a.get_update())
    del ta[0:1]
    return a.get_update()


def _run_node(update: bytes, rels: list[bytes]) -> dict:
    b64 = [base64.b64encode(r).decode() for r in rels]
    payload = {"update": base64.b64encode(update).decode(), "rels": b64}
    done = subprocess.run(["node", "-e", NODE_SCRIPT, str(YJS)], input=json.dumps(payload),
                          capture_output=True, text=True, timeout=60, check=True)
    return json.loads(done.stdout)


@pytest.mark.skipif(shutil.which("node") is None or not YJS.exists(), reason="node or yjs missing")
def test_server_and_yjs_resolve_each_others_positions_identically():
    update = _edited_doc()
    doc = Doc()
    doc.apply_update(update)
    current = str(doc.get("content", type=Text))
    pairs = [(i, a) for i in range(len(current) + 1) for a in (positions.AFTER, positions.BEFORE)]
    ours = positions.encode(update, pairs)

    result = _run_node(update, ours)
    assert result["text"] == current
    expected = [i for i, _ in pairs]
    assert result["theirs"] == expected, "Yjs resolves server-made positions differently"

    theirs = [base64.b64decode(o["b64"]) for o in result["own"]]
    assert positions.decode(update, theirs) == [o["i"] for o in result["own"]]


def test_positions_follow_edits_before_them():
    doc = Doc()
    text = doc.get("content", type=Text)
    text += "Straße und Brücke"
    start, end = positions.encode(doc.get_update(), [(11, positions.AFTER), (17, positions.BEFORE)])
    text.insert(0, "Über die ")
    assert positions.decode(doc.get_update(), [start, end]) == [20, 26]
    assert str(text)[20:26] == "Brücke"
