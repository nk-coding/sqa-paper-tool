# Notifications

What happens in a project's review (comments, replies, mentions, suggestions, claims, reviews and
sign-offs) reaches the people it concerns: in the app (the bell), and by mail or Rocket.Chat if the
server has them switched on. Decided in [ADR 6](./decisions/0006-notifications); this page describes
how it is built. The user's view: [Notifications](../guide/notifications).

## The record

Notifications are **not** derived from the project events (`NOTIFY project_events` → SSE): those are
per process and lossy. Each review write records its notification in the **same transaction** as the
write (`notify/record.py`, `record(conn, who, kind, project_id, Target, Hint)`): if the comment
commits, its notification exists; if it rolls back, there is none.

| table (migration 033) | what |
|---|---|
| `notification_events` | one row per write: `kind`, actor (`actor_user_id`, `actor_label`, `via` = `user`, `token`, `guest`, `system`), target (`target_type`, `target_id`), `file_id`/`file_path`, `snippet` (140 characters, for the inbox), `body` (the review text, cut at 1,000 characters, for external messages), `detail` (e.g. the review state, the group name), and for comments `comment_id` (deleting the comment deletes its events and notifications) |
| `notifications` | the fan-out: one row per recipient and event (`UNIQUE (event_id, user_id)`), `reason` (`mention` > `participant` > `watching`; `owner` for the archiving notice), `read_at` |
| `comment_mentions` | `(comment_id, user_id)`: the members a comment mentions |
| `project_members.notify_level` | the member's watch level: `all`, `participating` (default), `mentions`, `off` |

Fan-out happens when the event is recorded (a project has tens of members). An event nobody receives is
not stored.

### Producers and kinds

Every producer sits next to its `_ext.publish` in `writing/` (guard
`test_every_review_writer_records_its_notifications.py`: each listed producer records its kinds, every
kind of the schema has a producer, no unlisted module of `writing/` records any):

| kind | producer | participants (besides watchers) |
|---|---|---|
| `comment.thread` | `comments.create_thread` | — (mentioned members get `mention`) |
| `comment.reply` | `comments.add_comment` | the thread's author and everyone who wrote in it |
| `comment.mention` | `comments.edit_comment` | only the members the edit newly mentions; no watchers |
| `comment.resolved`, `comment.reopened` | `comments.set_resolved` (only when the state changes) | the thread's people |
| `suggestion.created` | `suggestions.create` | — |
| `suggestion.accepted`, `suggestion.rejected` | `suggestions._decide` (not `stale`) | the suggestion's author |
| `claim.created` | `claims.create` | — |
| `claim.reviewed` | `review.set_review` (verified or rejected; not a reset) | the claim's creator |
| `group.signed_off`, `group.revoked` | `groups.sign_off`, `groups.revoke` | the group's creator and earlier signers |
| `project.auto_archive_soon` | `notify/archive_notice.py` (hourly) | the owner (reason `owner`), any level |

**Tracked changes record nothing**: typing with track changes on is editing (file changes are not an
event, ADR 6 decision 1), and bulk decisions over hundreds of them would flood the inbox. Statements the
agent records are not claims and stay silent.

### Who receives

- **Only regular members**: accounts with a `project_members` row (and not disabled) when the event is
  recorded. Share-link visitors, signed in or not, act (as `via = guest`) but never receive and are
  never mentioned; tokens act but never receive.
- **The actor never receives** their own action. An agent token and the project chat act as their user:
  the user is the actor, the event says `via = token`, the UI reads "Anna (via agent)".
- **The watch level decides**: *All* gets `watching`, `participant` and `mention`; *Participating* gets
  `participant` and `mention`; *Mentions* only `mention`; *Off* nothing. The archiving notice
  (`owner`) ignores the level.

## Mentions

`notify/mentions.py`: `@username` (case ignored; a trailing `.`, `-` or `_` ends the sentence, not the
name; an e-mail address is not a mention) is resolved on save **against the project's members only**.
Resolved mentions are stored; rows only grow, so an edit notifies only members it newly mentions and
never the same one twice (also not after removing and re-adding the name). Comments come back with
`mentions: [{id, username, display_name}]` for the names their text still contains; the UI renders them
as pills with the display name (`CommentText.vue`), and any other `@word` stays text.

The comment boxes (new comment, reply, edit) are `MentionTextarea.vue`: after `@` they list the
project's members (`GET /projects/{id}/members`, loaded once per project, `lib/notifications/mentionPeople.ts`)
by username or a word of the name; ↑/↓, Enter or Tab, Escape. Keys the list does not use go on to the
box's owner, so Enter still sends a reply. Share-link guests get no list (the member list they may read
has no usernames).

## Watch level

`GET|PUT /api/projects/{id}/notify-level` `{level}`: the member's own, in person only. The gate is
`project_viewer("viewer", tokens_ok=False, guests_ok=False)`: tokens and share links get 403 (agent-parity
row `project.notify_level`, excluded: a token has no inbox; guard
`test_tokens_cannot_change_a_members_watch_level.py`). Project settings → *Notifications*
(`ProjectNotifySettings.vue`, `?projectSettings=notifications`) shows the four levels to every member.

## The inbox

`notify/inbox.py`, routes below `/api/me` (`current_user`: session only, tokens get 401):

- `GET /api/me/notifications?unread=&limit=&before=` → `{items, unread}`, newest first. Only projects the
  person is still a member of (leaving a project hides its notifications). Each item:
  `{id, kind, reason, read_at, created_at, project: {id, title}, actor: {label, via}, target: {type, id},
  file_id, file_path, snippet, detail}`.
- `POST /api/me/notifications/read` `{ids}` or `{all: true}` → `{unread}`.

The **bell** (`components/notifications/NotificationBell.vue`) sits at the foot of both rails above the
settings gear (not for share-link guests): an icon with its name and the unread count as tooltip, a dot
while anything is unread. Its popover (`NotificationInbox.vue`) has *Unread* / *All*, *Mark all as read*
and one row per notification (list keyboard of `lib/rowList.ts`); a row opens its target and is marked
read. The store (`stores/notifications.ts`) reloads when the popover opens, when the window regains
focus and every 60 s while the page is visible; there is no per-user stream.

**Retention** (hourly housekeeping): read notifications older than 90 days and all older than 180 days
are deleted, then events nobody holds any more.

## Deep links

A project route takes `?thread=<id>`, `?suggestion=<id>`, `?claim=<id>` (manuscript) or `?group=<id>`
(Verify). `lib/notifications/deepLink.ts` (`useDeepLink`) waits until the view's data holds the target,
opens it, and removes the parameter (replace, no history entry); a target that never turns up (deleted,
not visible) is given up after 10 s. The manuscript (`useReviewDeepLink`, mounted by `EditorWorkspace`)
opens the item's file at its passage, opens the review margin and focuses the card; a decided suggestion
has no card and opens at its passage. Verify sets its group switch to the group. The archiving notice
links to Project settings → *Archive and delete*.
