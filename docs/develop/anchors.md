# Anchors

Comments, claims and suggestions point at a range of project text without changing it (stand-off
annotation; the `.tex` stays clean). The range must follow live edits, and it must survive edits
that arrive as plain text from outside: a git push, a restore, an agent replacing a file. Code:
`backend/src/sqa_papers/anchors.py`, `ydocs/positions.py`, `ydocs/textquote.py`; table `anchors`.

## What an anchor stores

| Part | Purpose |
|---|---|
| `rel_start`, `rel_end` | Yjs `RelativePosition` bytes (start sticks to its first character, end to its last); exact while the characters exist. See [Live editing](./live-editing#relativeposition-interop-pycrdt-workaround). |
| `quote`, `prefix`, `suffix` | the anchored text and 32 characters on each side (W3C TextQuoteSelector) |
| `pos_hint` | the last known start offset |
| `state`, `confidence` | result of the last resolve |

The browser creates anchors from its own `RelativePosition`s (`rel_start`/`rel_end` in the request
body, base64), so it never has to agree with the server on numeric offsets. Server-side callers
(agent tools, sidecar import) pass code point offsets. Every API shape of a comment, claim or
suggestion carries `{id, file_id, path, start, end, quote, state, confidence, rel_start, rel_end}`;
browsers place highlights from `rel_start`/`rel_end`, the offsets are for server-side use.

The editor decodes those positions only once the file's text has synced (`ContributionArgs.synced`;
`components/editor/annotations/editor/layer.ts`). A Monaco model starts empty and the synced text
arrives as one insert: anchors placed before it clamp to offset 0 and are stretched over the whole
file by that insert. Until then no highlight, gutter mark or margin card is drawn (the margin waits
for `placedIn(file)` of the annotations store), and line markers never grow with inserted text
(`annotationsWaitForTheSyncedTextBeforeTheyAreDrawn.test.ts`).

## Resolving

1. **Sticky**: decode the relative positions. If the text between them still holds the stored
   quote — similar to it (normalised Levenshtein similarity ≥ 0.6), or containing at least 60 % of
   it in order (`textquote.retained`) — the anchor is `ok`. The second test is what lets a passage
   grow: text inserted inside the range (a dropped quotation, a new clause, an agent edit) moves the
   sticky end along, and a long insertion would otherwise drop the plain similarity below 0.6 and
   orphan an anchor whose text is all still there
   (`test_anchors_grow_with_long_text_inserted_inside_them.py`).
2. **Fuzzy, same file**: search the quote in the file. Candidates are exact occurrences, else
   approximate ones from diff-match-patch's bitap matcher on the quote's first and last 32
   characters. Each candidate is scored like the Hypothesis client: quote similarity (weight
   50), prefix (20), suffix (20), distance to `pos_hint` (2). A candidate needs a quote score
   ≥ 0.6; quotes shorter than 8 characters also need their context to match (≥ 0.5).
3. **Fuzzy, whole project**: the same search in every other text file (confidence × 0.95).
4. Otherwise a sticky range that is still weakly similar (≥ 0.4) is kept as `fuzzy`; else the
   anchor is **orphaned**.

After a good resolve the stored quote, context, position hint and (for moved anchors) the
relative positions are refreshed, so the next external edit is matched against the current
wording. An anchor found by fuzzy search stays `fuzzy` (shown as such) until it is re-created.

| State | Meaning |
|---|---|
| `ok` | the sticky positions still hold the quoted text |
| `fuzzy` | found again by quote search (or only weakly similar); worth a look |
| `orphaned` | not found; kept with its quote, listed under *Orphaned* |

**When resolving runs.** Listing comments, claims or suggestions resolves their anchors (one
probe pass per file for all of them). Orphans are not searched again there; the full pass
`reanchor_project` (after a git push and after a restore) retries them too and returns counts
per state plus how many moved to another file.

**Why anchors get orphaned.** The quoted text was deleted, or rewritten so far that no place in
the project scores above the thresholds. A typical case is a push that rewrote a paragraph
wholesale: the CRDT identity of its characters is gone (the push is applied as a minimal diff,
but a fully rewritten paragraph has nothing in common), and the new wording does not resemble
the old quote. Edits in the browser almost never orphan an anchor unless the anchored text
itself is deleted. There is no "re-attach" action yet: re-create the annotation on the new text.

**Suggestions** may anchor an empty range (an insertion). A [tracked change](./track-changes)
re-attaches its anchor whenever its author's typing grows it (`PATCH /suggestions/{id}`). Accepting one resolves the anchor and
applies the replacement with `expect = {start: original}`; an orphaned anchor or a changed
original marks the suggestion `stale`.

## Why this design

- Inline macros (`\claim{…}`) would make the LaTeX depend on the tool and break with every
  other editor; stand-off anchors keep the `.tex` portable and git diffs clean.
- Sticky positions alone die with their characters, and quotes alone are ambiguous; together
  they are exact in the common case and robust after rewrites. The quote/context scoring is
  the approach browser annotation tools (Hypothesis) use for the same problem.
- The claims also go to git as `.sqa/claims.json` with quote, context and position hint, so they
  can be re-anchored from the file alone (sidecar import uses the same quote lookup).
