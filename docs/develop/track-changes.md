# Track changes

Word / Google Docs "suggesting" mode for the LaTeX editor: with **Track changes** on, what a person
types does not change the text for anybody; it becomes their own pending change that an editor
accepts or rejects. User guide: [Comments, suggestions and the Review panel](../guide/writing-review#track-changes).
Code: `frontend/src/components/editor/trackChanges/`, `frontend/src/lib/trackChanges/`,
`backend/src/sqa_papers/writing/tracked.py`; migration `016_tracked_changes.sql`.

## What existed before

[Suggestions](../guide/writing-review#suggestions) were already stand-off tracked changes: a pending
replacement of an anchored range (`suggestions` + `anchors`), drawn as struck text plus the injected
replacement, accepted through `ydocs.service.apply_edits` with `expect = {start: original}` (a changed
passage turns the suggestion `stale`). But they were made one at a time through a form (select →
*Suggest edit* → type the replacement) or by the project agent. Typing in the editor always changed
the shared text directly, commenters could not type at all, and there was no accept/reject all.

## Model: a tracked change is a suggestion

Every tracked change is an ordinary suggestion with `tracked = true`. That keeps one review path
for people, the project agent and token agents (margin cards, hover cards, accept/reject, stale
detection, re-attach, PDF marks, the agent tools), and it keeps the central invariant of
[live editing](./live-editing): **the Y.Text holds accepted text only.** Git snapshots, history,
search, word count, downloads and the compiled PDF are projections of the Y.Text, so they contain
only accepted text without knowing that track changes exist.

The alternative — inserting tracked text into the Y.Text with Yjs formatting attributes and
filtering it out in every projection, as rich-text editors do — was rejected: every projection
(git bridge, compile, search/replace, spell check, anchors, the agents' file tools, SyncTeX) would
have to learn to skip unaccepted text, and a single forgotten one would leak suggestions into the
PDF or a commit. Stand-off changes cost nothing outside the editor.

## In the editor

**The gate** (`trackChanges/gate.ts`). y-monaco forwards every model change to the Y.Text. The
gate takes that listener over (it disposes y-monaco's `_monacoChangeHandler` of the pinned
y-monaco 0.1.6 and installs its own in the same slot, so `binding.destroy()` still cleans up):
while not tracking it forwards exactly like y-monaco; while tracking it forwards nothing, hands the
edit to the tracker and puts the model back to the Y.Text with one minimal edit. The edit is taken
in a microtask after Monaco's command (Monaco is still placing the cursor during the change event).
Remote updates keep reaching the model through y-monaco's observer; the binding's mutex tells them
apart. During IME composition the model keeps the composed text and the whole composition is one
edit at `compositionend` (a diff of model and Y.Text).

Because the model only ever differs from the Y.Text inside one microtask (or one composition),
every other offset consumer — anchors, the annotation layer, remote cursors, spell check, the
outline — keeps working on accepted-text offsets unchanged.

**Coalescing** (`lib/trackChanges/fold.ts`, pure). The person's own pending changes are ranges of
the accepted text with a replacement; each change is drawn as the struck range followed by its
inserted text ("ghost", Monaco injected text). An edit is folded into them:

| The person … | becomes |
|---|---|
| types where an own change ends | the change's text grows — one change per passage, not per key |
| types right before an own pure deletion | that deletion turns into a replacement |
| presses Backspace at the end of an own change's text | the text shrinks; past its start the struck range grows left |
| deletes next to or across own changes | one merged struck range; texts strictly inside a replaced selection go, the others stay in order |
| deletes inside own struck text | it moves past it (Delete at its start extends it right, Backspace at its end left) |
| ends up with a change that changes nothing | the change vanishes (withdrawn) |

Folding works on accepted-text offsets only, so a multi-cursor edit folds range by range.
Other people's changes are never merged with one's own; overlapping changes of different people
coexist, and accepting one may make the other stale.

**The caret.** Monaco always draws the cursor *before* injected text at its position, which would
leave the caret in front of the text being typed. While the caret sits at the end of an own change,
that change's text is drawn with a caret bar after it (`annot-caret`) and the native cursor is
hidden (`track-caret-ghost` on the editor). The injected text itself has no cursor stops: an own
pending insertion is edited at its end (typing, Backspace) or by undo, not by clicking into it.
Auto-closing brackets and quotes are off while tracking (the pair would land in the change while
the caret stays after it).

**Undo/redo** while tracking work on the own tracked changes (snapshots of them, one step per
burst of typing within 0.7 s; `tracker.ts`); the Y undo stack has nothing of tracked typing.

**Saving** (`sync.ts`). Changes show at once through a local layer of the annotations store
(`store.setLocal`, `lib/trackChanges/overlay.ts`): the editor's version replaces the server's row
with the same id, unsaved ones are added, withdrawn ones hidden. 0.6 s after the last keystroke the
editor saves: `POST /suggestions {tracked: true}` for a new change, `PATCH /suggestions/{id}` with
the new replacement and range (Yjs relative positions plus offsets) for a grown one, `DELETE` for a
vanished one; one pass at a time, again before any accept/reject (the store flushes first and maps
a local id to its server id) and when the tab closes. Own tracked changes the server lists (after a
reload, from another tab) are adopted, so typing next to them grows them; a change someone accepted
or rejected, or that went stale, is dropped on its `suggestions` event.

## Who tracks

`lib/trackChanges/mode.ts`:

- **Editors and owners** switch *Track changes* in the editor toolbar; the choice is remembered per
  project in the browser (`sqa-papers-track-changes-<project>`).
- **Everyone tracks** is the project setting `settings.track_changes` (Project settings →
  Manuscript, or `update_project_settings(track_changes)`): the switch is locked on for everybody.
- **Commenters always track.** It is the only way they type; their editor is writable while the
  websocket still drops their document updates (they never send any). Before, commenters had a
  read-only editor.
- **Share-link guests and viewers** never track: a tracked change needs an author the server can
  recognise to revise it (`created_by`), and guests have none. A guest *editor* keeps typing
  directly — unless everyone tracks, then the guest's editor is read-only.

## Server

- `suggestions.tracked`, `suggestions.updated_at` (migration 016) and the author's name in list
  responses (`author`).
- `PATCH /suggestions/{id}` (`tracked.revise`): only the author (`created_by`; tokens act as their
  owner), only while pending. A new range re-attaches the anchor and its text becomes `original`
  (what accept expects). A revision equal to the text it replaces withdraws the suggestion.
  The agent's evidence links stay for the sentences the new replacement still contains.
- `DELETE /suggestions/{id}` (`tracked.withdraw`): the author withdraws; the row and its anchor are
  deleted and a `suggestions` event with status `withdrawn` is published.
- `POST /suggestions/decide-all` (`tracked.decide_all`, editor): accept or reject every pending
  suggestion, optionally of one file and one author (user id or `agent`), oldest first, each in its
  own savepoint: a stale one is marked stale and counted, a failing one (read-only file) is counted,
  the rest go on. At most 2000 per call.
- Agent parity ([table](./agent-parity)): `list_suggestions` shows `tracked` and `author`;
  `revise_suggestion`, `withdraw_suggestion`, `review_all_suggestions`,
  `update_project_settings(track_changes)`.

## In the Review panel

Tracked changes are suggestion cards (a pen icon marks them) and hover cards ("Tracked change"),
drawn in their author's colour (`annot-tone-a<n>`: the project agent keeps red/green, people get one
of four colours by a hash of their id). Their inline accept/reject buttons show only on the focused
change, so typing is not interrupted by buttons; the hover card and the panel's row have them. The
panel's *Accept or reject all* menu (editors; under the header with *This file*, in each file group's
header with *Document*) acts on this file, on one author in this file, or on
the whole project.

## Limitations

- An own pending insertion cannot be edited in the middle (the caret cannot enter injected text);
  Backspace from its end, undo, or reject and retype.
- A remote update that arrives during an IME composition is folded into the composed edit's diff.
- A tracked change is plain text: LaTeX structure is not understood, a change may span half a
  command, and accepting it applies exactly that text.
- Share-link guests cannot track changes (see above).

Guards: `trackedTypingCoalescesIntoOneChangePerPassage.test.ts`,
`ownChangesOverlayTheServerListUntilSaved.test.ts`,
`trackChangesIsForcedForCommentersAndByTheProject.test.ts`,
`trackedChangesShowTheirAuthorAndTheCaretAfterTheirText.test.ts`,
`test_writing_tracked_changes_are_revised_by_their_author_and_decided_in_bulk.py`,
`test_writing_agents_revise_withdraw_and_decide_all_tracked_changes.py`.
