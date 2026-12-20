# Live editing

Writing projects are edited by several people at once. The source of truth for every text file
is a **Yjs document in Postgres**; git, compile and downloads are projections of it. Code:
`backend/src/sqa_papers/ydocs/`, `api/routes/ydoc_ws.py`, `frontend/src/lib/collab/`.

```
 browser: Monaco + y-monaco ── y-websocket ───────▶ room (pycrdt Doc, one per file per process)
                                                      │ append                ▲ LISTEN ydoc
 agents, git push, restore, sqa-refs.bib ─ ydocs.service ─▶ ydoc_updates ── NOTIFY ydoc '<file>:<id>'
```

## Storage

- One `Y.Doc` per text file with a single root `Y.Text` named `content`. Binaries (images,
  PDFs, fonts) are blobs, not CRDT.
- Every change is one row in `ydoc_updates` (the Yjs update plus `origin` =
  `user|guest|agent|token|git|system` and the user, token or share link behind it). The same
  statement marks the project dirty (`projects.dirty_at`, picked up by the
  [git snapshot](./git-bridge)) and its sources changed (`projects.sources_changed_at`,
  `autobuild_since`, picked up by the [automatic build](./compile#automatic-builds)) and calls `pg_notify('ydoc', '<file_id>:<update_id>')`, which
  Postgres delivers on commit.
- **Compaction** merges a file's updates into `ydoc_snapshots` and deletes the merged rows in
  the same transaction: after 200 pending updates, and when a room unloads. Appends hold a
  *shared* per-file advisory lock until commit; compaction needs the *exclusive* one and skips
  when it is busy. So when compaction runs, every update id handed out for the file is
  committed, and later appends get higher ids. Readers load snapshot and later updates in one
  statement (one MVCC snapshot).

## Rooms

A room is the in-memory `Doc` of one open file in one API process (`ydocs/rooms.py`), serving
`GET /api/projects/{project_id}/ws/{file_id}` with the y-websocket protocol (sync step 1/2,
updates, awareness).

- A client update is applied to the room and only the part new to the room is persisted, with
  the client's `Actor`, before the client's next message is handled. If persisting fails, the
  room closes all its clients; their providers reconnect and resend what the server lacks.
- One `LISTEN ydoc` connection per process feeds updates written elsewhere (other replicas,
  the worker, `ydocs.service`) into open rooms. Ids a room wrote itself are skipped; applying an
  update twice is a no-op anyway. A missing row (compacted meanwhile) or a listener reconnect
  reloads the full state.
- Because CRDT updates commute, any number of API replicas and the worker can write; no sticky
  routing is needed. Presence (awareness) crosses replicas too, see [Presence](#presence).
- A room without clients unloads (and compacts) after 30 s. A client more than 2000 messages
  behind is dropped and reconnects.

**Per-socket limits.** A message over 2 MB (`MAX_MESSAGE_BYTES`) closes its socket with **4413**.
Each socket is throttled by a token bucket (50 messages/s, burst 200; a message costs 1 plus its
size in 64 KiB blocks): over the rate the server simply reads that socket more slowly. A message
the room cannot decode (truncated frame, garbage state vector, update or awareness) closes **only
its sender** with **4400**; pycrdt applies an update all or nothing, so the room and its other
clients carry on unchanged. Only a failure of the room itself (persisting) still closes all of
its clients.

**Roles.** The socket is authorised like REST (`projects.access.viewer_for_ws`: session cookie,
`?share=` + `?guest=`, or a Bearer token). Viewers and commenters (members, view and comment
links) sync and share presence, but their document updates are dropped (`ydoc_ws.writable`); generated files are read-only for every client. The server
accepts the socket and then closes with **4401** (no access), **4403** (an agent token or
share-link guest asking for the generated `sqa-refs.bib`) or **4404** (not a text file of the
project): browsers only see close codes after the handshake, and y-websocket stops reconnecting
on 4400–4499. The live `sqa-refs.bib` lists confidential papers, so tokens and guests never join
its room; they read the filtered copy from `GET …/files/{id}/raw`, which is what the editor loads
for guests.

**Re-checks.** Access is not only checked when the socket opens (`projects.access.recheck`, not
audited): on internal `access` project events (share link revoked, member removed or role
changed) and every 30 s (`events.RECHECK_SECONDS`). Lost access (revoked link or token, removed
membership, ended session) closes the socket with **4401**; a role below editor makes the
socket read-only, and editor again makes it writable, without a reconnect. A failed database
lookup keeps the socket; the next check decides.

**Undo** uses a `Y.UndoManager` that tracks only this editor's origin
(`frontend/src/components/editor/monaco/undo.ts`), so it undoes only your own changes.

**Track changes** sits between Monaco and y-monaco: while it is on, typing never reaches the
Y.Text and becomes the person's own pending suggestions instead, so the Y.Text keeps holding only
accepted text ([Track changes](./track-changes)).

**Never waits on a compile.** Opening a file (room load), persisting an edit (append, which also
updates the project row's `sources_changed_at`) and opening a project (the build list's
`request_if_stale`) must finish while a compile of the same project runs. So no transaction is
open across the call to the compile service: the automatic build's claim commits before it
compiles, `builds.service` decides under the `builds:<project>` advisory lock in a short
transaction and compiles without a connection, and a second request for a running build polls
instead of waiting on a lock ([Compile service](./compile)). Guard:
`test_ydocs_a_running_compile_never_blocks_joining_a_document.py` (a held fake compiler; open,
join and append each finish within 2 s).

## Presence

Two layers, both independent of which API replica a browser is connected to.

**Cursors (awareness)** travel inside a file's room as y-websocket awareness messages and between
processes as `NOTIFY yawareness '{"f": file_id, "o": origin, "u": base64(update)}'`
(`ydocs/relay.py`, `RoomManager` in `ydocs/rooms.py`). `origin` is a random id per room manager
(one per process and event loop), so a process skips its own notifications; the room's existing
`LISTEN` connection also listens on `yawareness` and applies the others' updates to the open room,
which broadcasts them to its clients.

- **Identity is the server's** (ADR 3 §9, `ydocs/identity.py`). Every awareness message of a socket
  passes `identity.stamp` before the room applies it: the socket owns one Yjs client id, the first
  it announces that no other peer holds, and entries for any other id are dropped, so nobody moves or
  removes another peer's cursor. `user.name` and `user.color` are replaced by the socket's: the
  name the server resolved (`identity.label`: display name; share-link visitors "Name (guest)",
  agent tokens "Name (agent)") and a palette colour derived from the user, token or link. The
  browser's own local state keeps what it set; everyone else sees the stamp.
- **Throttle.** Per client at most one relayed update every 100 ms (`relay.INTERVAL`); changes in
  between are coalesced: the update is encoded when it is sent, so it carries the newest state.
- **Size.** Postgres allows NOTIFY payloads below 8000 bytes; a relay payload over 7900 bytes is
  dropped (logged), never split. A cursor state is a few hundred bytes.
- **Late joiners.** A room created in a process sends `{"f", "o", "q": 1}`; the other processes
  answer with their clients' current states. A listener reconnect does the same for every room.
- **Leaving and dead processes.** A client's removal is relayed like any change. Relayed states
  not renewed for 45 s (browsers renew every 15 s) are dropped, so cursors of a crashed replica
  disappear.

**Project presence** (who has which file of the project open; the avatars in the editor header,
an overlapping stack that spreads apart on hover or focus, `PresenceAvatars.vue`) is the `presence` project event, `{users: [{key, name, color, file_id}], total}`
(`ydocs/presence.py`):

- Every document websocket has a row in `project_presence` (unlogged table): written when it
  joins, deleted when it leaves, `color` updated from the (server-stamped) awareness `user.color`
  (only `#rgb`…`#rrggbbaa`). Each change publishes the whole list (at most 30 entries sorted by name;
  `total` counts all), so payloads stay far below the NOTIFY limit.
- **Ordering.** Each change re-reads the list under a per-project transaction lock
  (`presence:<project>`), so two changes made at the same moment on different replicas (a cursor
  colour here, a guest joining there) never publish two lists that each miss the other: the last
  event always shows both.
- **Privacy.** `key` is a random id per connection, never a user id, so members, guests and
  tokens all receive the same list. `name` is the server's name for the connection (the user's
  display name, a share-link guest's guest name marked "(guest)"), not what the browser puts into its
  awareness:
  nobody can appear as someone else. `file_id` is null once the file was deleted.
- **Expiry.** The process holding a socket refreshes its rows every 15 s (re-inserting rows that
  vanished, e.g. after a database crash truncated the unlogged table). Rows without a heartbeat
  for 45 s are hidden at once and deleted by the next sweep of any process with an event hub,
  which publishes the shorter list.
- **Snapshot.** Every SSE stream starts with a `presence` frame with the current list, then
  follows the events.

Guards: `test_ydocs_awareness_reaches_browsers_on_another_api_process.py` (two app instances on
one database), `test_projects_presence_shows_guests_by_name_and_never_user_ids.py` and
`test_a_peer_shows_only_the_server_given_name_and_only_its_own_cursor.py`.

## Server-side writes

Agents, git pushes, restores and the managed `sqa-refs.bib` write through `ydocs.service`:

- `replace_text(file, new_text)` diffs the current text against the target with
  diff-match-patch (semantic cleanup) and applies the result as inserts/deletes in **one**
  transaction. Untouched characters keep their CRDT identity, so anchors, comments, claims and
  concurrent browser edits survive a "replace the whole file".
- `apply_edits(file, [(start, end, text)], expect={start: old})` applies exact edits and refuses
  (`ValueError`) when the text at an offset is not what the caller saw — that is how a
  [suggestion](../guide/writing-review#suggestions) turns *stale* instead of overwriting.
  Each replacement keeps the anchors at its edges covering it (common ends left alone, new text
  after the first replaced character; [Anchors](./anchors#edits-at-an-anchor-s-edge)); the
  browser forwards Monaco's replacements the same way (`lib/collab/replaceInText.ts`).
- Server-side writers of one file are serialised by a transaction-level advisory lock: two
  concurrent "replace with X" must not both insert X.

Offsets on the server are Python string (code point) offsets; pycrdt indexes `Text` in UTF-8
bytes and `ydocs.text` converts. The browser works in UTF-16 offsets, so it exchanges positions
as Yjs `RelativePosition`s, never as numbers.

## RelativePosition interop (pycrdt workaround)

Anchors store Yjs `RelativePosition` bytes that both sides must read and write identically
(`ydocs/positions.py` ⇄ `frontend/src/lib/collab/relpos.ts`). pycrdt's own
`sticky_index`/`get_index` mix UTF-8 byte and UTF-16 offsets inside an item (wrong positions after
any non-ASCII character) and panic at the end of the text, so they are not used. Instead:

- **Encode**: insert a probe character (private-use area) at the offset in a throw-away copy of
  the document, read the ids of the characters it was attached to from the resulting update
  (`origin` = left neighbour, `rightOrigin` = right neighbour), and write the bytes Yjs
  `encodeRelativePosition` writes: `00 <client> <clock> <assoc>`, or `01 "content" <assoc>` at
  the start/end of the text.
- **Decode**: integrate a hand-written probe item whose `origin` is the referenced character
  into a copy and see where it lands; a probe from the smallest unused client id sorts right
  after its origin. Deleted targets still resolve to where they were. Each probe is a character the
  text does not contain, private use first (BMP, then planes 15–16), then any other code point (an
  astral probe counts two in the Yjs clock); with fewer free characters than anchors the decode runs
  in smaller chunks, so a file full of private-use characters still decodes (guard
  `test_anchors_decode_in_a_text_full_of_private_use_characters.py`; before, `StopIteration` failed
  every claims/threads/suggestions call of the project).
- **Astral characters**: pycrdt splits a string item at a *code point* offset where the origin's
  clock counts UTF-16 units, so a probe whose origin follows an emoji in the same item lands one
  character too far right per astral character before it. When the text holds astral characters,
  decode re-encodes the few candidate offsets left of each landing (encode is exact) and keeps the
  one whose character carries the referenced id (guard
  `test_anchors_decode_exactly_after_astral_characters.py`).

`assoc` follows Yjs: `0` sticks to the character right of the offset (range starts), `-1` to the
one left of it (range ends). Guards: `test_anchors_relative_positions_match_yjs.py` (byte format
against Yjs) and `relposFollowsEdits.test.ts` (browser side).

## Project events

Everything that is not text travels as **project events**: `NOTIFY project_events '<json>'`, sent
to the browser by `GET /api/projects/{id}/events` (SSE) as `files`, `build`, `comments`, `claims`,
`suggestions`, `refs`, `git`, `members`, `project`, `presence` ([Presence](#presence)), with a
keep-alive every 20 s (`projects/events.py`).

- **One `LISTEN` per process.** A hub per event loop holds the only `LISTEN project_events`
  connection and fans events out to in-memory subscriber queues; it starts with the first
  subscriber and stops with the last. A subscriber more than 500 events behind is dropped (the
  browser reconnects and refetches). After a listener reconnect every subscriber gets a
  synthetic `access` event, since notifications may have been missed.
- **Caps.** At most 8 concurrent streams per viewer identity (the token, else the user, else the
  share link) and 200 per project; beyond that the route answers **429** `too_many_streams`.
- **Re-checks.** Like the websockets, a stream re-resolves its viewer every 30 s and on `access`
  events, and ends once access is gone. `access` events are internal and never sent to
  browsers.

## Project search and replace

The editor's search panel ([user guide](../guide/writing-search)) calls
`GET /api/projects/{id}/search` (viewer) and `POST /api/projects/{id}/replace` (editor); code in
`backend/src/sqa_papers/projects/search.py` and `api/routes/project_search.py`, in the browser
`frontend/src/components/editor/search/`.

- **Semantics** follow the in-file find (Monaco's find widget): plain text is literal, regex mode
  is multi-line, the replacement knows `$&`, `$1`…, `$$` and `\n`/`\r`/`\t`/`\\`; "whole word"
  means a match neither starts nor ends inside a word. Include/exclude are comma-separated,
  VS Code-like globs (`*`, `?`, `[…]` within a name, `**` for any folders; without a slash a pattern
  matches a name in any folder, a folder matches everything in it). Offsets in results are UTF-16 code units (what the editor counts), lines
  1-based.
- **Caps.** Query ≤ 1000 characters, replacement ≤ 10 000, filters ≤ 500 characters with at most 16
  wildcards (`*` runs, `?`, `[`) per pattern; at most 2000 listed
  matches (`truncated` beyond); files over 4 M characters are skipped.
- **Regex timeouts.** Patterns run in the `regex` module with a time limit: 0.5 s per file and
  8 s for the whole search. A single file that exceeds its limit fails the request with 422
  `pattern_too_slow` (catastrophic backtracking fails fast instead of tying up a worker); when
  the total budget runs out the result is `truncated`. Broken or empty patterns are 422
  `invalid`. The chat's `search_project` grep runs in the same engine and limits
  (`projects.search.first_per_line`).
- **Globs never backtrack.** The API is one process and `re` holds the GIL for a whole match, so a
  glob is not translated into a regex (12 wildcards on a 24-character name took 0.36 s, ten times
  more per 4 characters). Between two wildcards a run of characters (or of path segments between
  two `**`) has a fixed width, so placing each run at its leftmost fit is exact; matching is linear
  in path × pattern (`_pieces_match`; guard `test_hostile_patterns_and_texts_never_stall_the_api.py`).
- **Replace** is all files or none. The body names the target files, the match counts the user
  saw (`expected_counts`) and optionally one match (`match_from`); any difference is 409 and the
  panel searches again. Each file gets one `ydocs.service.apply_edits` call with the expected
  text at every offset, so live editors receive the edits and anchors on untouched text survive.
  Generated files are skipped (`skipped`); a `files` event (`action: "replaced"`) follows.
- External callers search `sqa-refs.bib` as it leaves the platform: tokens without the confidential
  papers that have no confirmed DOI/arXiv id, guests without any confidential paper (`refs.left_out`).
- The panel's UX follows mdeo-cloud's workbench search panel (EPL-2.0) and VS Code; it was
  reimplemented, no code copied (credited in `results.ts` and `ProjectSearch.vue`).

## Tokens in logs

Share tokens travel in URLs (`?share=` on EventSource, PDF and websocket URLs, `/git/s/<token>/`)
and agent tokens in headers that a mistake could log. `backend/src/sqa_papers/logscrub.py`
installs a `logging.Filter` on the root, `uvicorn`, `uvicorn.access` and `uvicorn.error` loggers
and their handlers that rewrites `share=<value>` to `share=***`, `/git/s/<token>/` to
`/git/s/***/`, and `sqa_share_…`/`sqa_pat_…` secrets to their non-secret prefix plus `***`.
`serve` installs it before uvicorn starts and the app factory again once uvicorn has configured
its handlers. nginx redacts the same values in its access log.
