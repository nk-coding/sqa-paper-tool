# Sources

Not every sentence of a paper rests on the literature. Some rest on the evaluation script, a log, or a
decision taken in a meeting. **Sources** hold that evidence beside the papers: a claim can cite a few
lines of a code file or a paragraph of a note just as it cites a sentence of a paper, and the tool tells
you when the code or the note changes under the claim.

Built so far: **code** (any UTF-8 text file: scripts, logs, configuration) and **notes** (Markdown
written in the tool). Data files, web links, images and agent-built HTML pages follow; until their
viewers exist, such a source opens as plain text.

## The Sources panel

**Sources** in the project rail (the paperclip, between Literature and Verify claims) opens the side
panel with the project's sources, one row each:

- the kind icon and the name, the key (`eval-py`), the project path of a project file and how many
  claims cite it;
- pills: the version (`v3`), *confidential*, *changed* (a newer version changed spans that claims
  cite; those claims show *changed* in Verify) and *lost* (a cited span could not follow the newest
  version, for example because its lines were deleted).

Filter the list by name, key or path. Hovering a row (or reaching its actions with Tab) shows: copy the
address, upload a new version (uploaded files), mark confidential, remove. Selecting a row opens the
source in the main area; clicking the active rail item folds the panel away, and **Show the source
list** brings it back.

Share-link guests see the open sources, read-only; confidential ones are hidden from them.

## Adding sources

Editors add sources with **+** in the panel header:

| Entry | What it does |
|---|---|
| Upload file | A text file becomes a new source (several at once; dropping files on the panel does the same). |
| From project file | Cites a file of the project tree (pushed with git, for example `code/eval.py`). The file stays where it is and stays editable; the source keeps a version of it whenever it has changed. |
| New note | Asks for a title and opens an empty note to write. |
| Add link | Shown disabled until the server can fetch web pages; then a URL becomes a source (only the URL leaves the house). |

Every source starts open. A member with the editor role can mark it **confidential** (row action, or the
switch in the source view): agent tokens then get only capped excerpts of it and share-link guests
never see it. A project file stays open, since it is in the tree, git and downloads anyway.

## Versions

A source never changes in place: every change makes a new **version** (`v1`, `v2`, …), and evidence
cites a span of one version. When a new version arrives, evidence **follows** it: a span whose text is
unchanged moves silently (lines inserted above it shift it), a span whose text changed moves too and
marks its claim *changed* so someone checks it again, and a span that cannot follow becomes *lost*.

The source view shows the newest version. The version switch in its header opens an older one;
**Compare** shows two versions side by side, the older on the left.

## Citing a span

Select lines in the viewer (drag over the text or the line numbers). The bar above the text shows the
selection's **address**, for example `src:eval-py@3f2a9c1b04de#L10-L42`: the key, the version and the
lines. From there:

- **drag** the address into the manuscript: the sentence at the drop place becomes a claim with the
  span as evidence (or the span joins the claim already there). Nothing is inserted into the text:
  sources have no `\cite`.
- **drag** it onto a claim card in the review margin: the span joins that claim's evidence;
- **Link to claim…** picks one of the project's claims from a list;
- **copy** the address, for an agent or a sidecar.

The chips at the right of the bar show the spans claims cite already; a chip selects its span.

You can also start from the claim: **Add evidence** on a claim card, or key **A** in Verify, has two
tabs, *Papers* and *Sources*. Under *Sources* pick a source, select lines in its viewer and choose
**Attach selection** (or **Attach whole source**).

## Notes

A note records what only people can vouch for: a decision, a parameter choice and why. The checker
never judges notes; a person verifies a claim that rests on one.

Editors write a note right in its viewer (the Markdown editor). It is saved two seconds after you stop
typing, and every save is a new version, so the note's history stays complete. Older versions are
read-only. Above the text, *Select cites* switches between **Lines** (`L3-L5`) and **Paragraphs**
(`p:2`, every paragraph the selection touches). A selection is saved before it is cited, so the address
always names text the server has.

## In Verify

In [Verify mode](./verifying-claims#verify-mode) source evidence is listed with its name, span and
version. Selecting it shows the source in its viewer with the span marked. For a span a newer version
changed, the pane shows the **diff** from the version the claim was checked against (its span amber)
to now (blue); *Now* switches to the current text. A lost span shows the version it stays pinned to.
Claim cards and hovers in the editor name a source span as *name · span* (`eval.py · L10-L42`).
