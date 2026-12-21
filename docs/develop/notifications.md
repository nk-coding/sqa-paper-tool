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
| `quotes.found` | `cited_quotes._notify` (a quote search that waited for its PDF ran) | the requester (reason `owner`), any level; no watchers |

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
opens the item's file at its passage, opens the Review panel and opens the item's row; a decided suggestion
has no row and opens at its passage. Verify sets its group switch to the group. The archiving notice
links to Project settings → *Archive and delete*.

## Channels and verification

Besides the inbox, notifications go out by **mail** and **Rocket.Chat**, both switched off by default
(`NOTIFY_MAIL_ENABLED`, `NOTIFY_ROCKETCHAT_ENABLED`). `notify/channels.py`, table `notify_channels`
(migration 034, one row per person and channel): `address`, `own_address` (mail: typed instead of the
directory e-mail), `verified_at`, `active_since` (only notifications from then on go out), `cadence`
(`soon` default, `hourly`, `daily`, `off`), `daily_hour` (8), `timezone` (Europe/Berlin), `language`
(`de`, `en`), the pending confirmation (`code_hash`, `code_expires_at`, `code_attempts`) and
`failures`/`paused_at`/`pause_reason`.

- **Mail follows the directory**: every OIDC sign-in (`auth/provisioning.py`) calls
  `follow_directory`, which sets the address to the directory e-mail, verified (ADR 6 decision 9), unless
  the person typed their own. Migration 034 gave every account with an e-mail its mail channel.
- **A typed mail address** is unverified until its confirmation link (random 256-bit token, stored hashed
  with `SECRET_PEPPER`, 24 h, single use) is opened while signed in as the same person:
  `/?settings=notifications&confirm=<token>` opens the account section, which posts the token and drops it
  from the URL. Typing the directory e-mail (or nothing) goes back to it, verified.
- **Rocket.Chat**: the person types their RC username (suggested: their sign-in username); the bot sends a
  6-digit code (hashed, 15 min, 5 attempts), typed into the account section.
- **Limits**: at most 5 confirmation messages per person in 24 hours (counted from the deliveries), so
  the app cannot be used to message strangers. Changing an address clears its verification and any
  code. Saving a channel resumes it after a pause.
- **The API never sends**: a confirmation is a row in `notification_deliveries` (`kind = 'confirm'`)
  holding the token or code in `secret` until the worker sent it (then it is cleared; only the hash
  stays). Nothing else ever goes to an unverified address (guard
  `test_an_unverified_address_receives_nothing_but_its_confirmation.py`).

Routes below `/api/me` (`current_user`; tokens get 401): `GET /me/notify-channels` →
`{channels: [{channel, available, address, own_address, suggested_address, verified, waiting, cadence,
daily_hour, timezone, language, paused, pause_reason}]}`; `PUT /me/notify-channels/{channel}` (address,
cadence, daily_hour, timezone, language; a new typed address is sent its confirmation when the channel
is available); `POST /me/notify-channels/{channel}/confirmation` (again); `POST
/me/notify-channels/mail/confirm` and `POST /me/notify-channels/rocketchat/verify` `{secret}`. A wrong
code still counts: the route commits the attempt before it answers 400.

The UI: Settings → *Notifications* (`NotifyChannelsSettings.vue`, `NotifyChannelBlock.vue`,
`?settings=notifications`) with one block per channel: status (*verified*, *waiting for confirmation*,
*not enabled on this server*, *paused*), address, the code field while Rocket.Chat waits, the cadence
and, for *Daily*, the hour. Every save sends the browser's time zone and the UI language. The project's
*Notifications* section says where messages go and links there.

## Delivery

`notify/delivery.py`, run by the worker every 60 s (`worker.deliver_due`, its own interval beside the
hourly housekeeping). `notification_deliveries`: `user_id`, `channel`, `kind` (`bundle`, `confirm`),
`project_id` (a *soon* bundle's), `notification_ids uuid[]`, `address`, `status` (`pending`, `sent`,
`failed`, `skipped`), `attempts`, `next_attempt_at`, `error`, `sent_at`.

**Planning** (`plan`, one worker at a time under a transaction advisory lock): for every verified channel
that is available, not *off* and not paused, it collects the person's **unread** notifications of
projects they still belong to, created since the channel became active, at most 3 days old (`STALE`:
nothing old floods a channel that was just switched on), and not yet in a bundle of that channel. Then:

| cadence | due when | one message covers |
|---|---|---|
| soon | the newest is 10 min old (2 min if one is a mention), or the oldest 60 min | one project |
| hourly | those from before the top of the hour | all projects |
| daily | those from before `daily_hour` in the person's time zone | all projects |

At most 12 bundles per person and channel in an hour (`PER_HOUR`, ADR 6 §6, read per channel so that
having both channels does not halve each); the rest wait for a later sweep.

**Sending** (`send_next`) claims one due row with `FOR UPDATE SKIP LOCKED` (two workers never send the
same message; guard `test_two_workers_never_send_the_same_delivery.py`) and checks again: notifications
read in the app meanwhile, of projects the person left, or of a disabled account are left out, and an
empty bundle is skipped (guard `test_a_notification_read_in_the_app_is_not_mailed.py`); a changed or
unverified address, a channel switched off, paused or no longer available skips it too. A failed send
is retried after 1, 5, 30 min, 2 h and 12 h, then the delivery is `failed`; 5 failed bundles in a row pause
the channel with the last error as the reason. A sent delivery's notifications stay unread in the inbox.

Housekeeping deletes finished deliveries after 30 days (longer than `STALE`, so nothing is sent twice).

## Messages

`notify/render.py` (words in `notify/phrases.py`, German and English): **who, what, where, the text and a
link** per notification, oldest first; a bundle shows 10 and summarises the rest ("Anna, Ben and 3
others: 7 more updates in the app"). Subject: the project and the one update or the count (digests: the
count across projects), control characters stripped, at most 120 characters.

- **The text** is the review item's own, stored on the event at record time (`notification_events.body`):
  comment and reply bodies, a suggestion's replacement and rationale as the members see them (an agent's
  suggestion stays withheld until accepted, `suggestions.message_text`), a claim's sentence of the
  manuscript, a review or sign-off note; cut at 1,000 characters with "… (continued in the app)".
  **Never paper content**: no evidence quote or item text, no evidence note (guard
  `test_an_external_message_carries_no_paper_content.py`). This is the one exception to "nothing but
  identifiers and titles leaves the house" (CLAUDE.md, ADR 6 decision 7).
- **Links** are built from `PUBLIC_BASE_URL` and ids only: `/p/<project>/files?thread=<id>` (and
  `suggestion`, `claim`), `/p/<project>/claims?group=<id>` (the Claims area), `/p/<project>?projectSettings=danger` for the
  archiving notice, and `/?settings=notifications` to change what one receives.
- **Formats**: plain text and a simple HTML part (everything escaped) for mail; Markdown for Rocket.Chat
  with Markdown and link syntax escaped and `@`/`#` made inert (a quoted mention pings nobody in the chat).
- Mails carry a signed **one-click unsubscribe** link (`notify/unsubscribe.py`): `<user>.<channel>.<HMAC>`
  keyed from `SECRET_PEPPER`. `GET /api/notify/unsubscribe?t=` shows a confirm button (scanners prefetch
  links), `POST` (also RFC 8058 `List-Unsubscribe-Post`) sets that channel's cadence to *off* and nothing
  else. It is the only `public` notification route (route guard list, CLAUDE.md).

## Transports

`notify/transports.py`: `send(address, Message)` returns or raises `TransportError` (retried with
backoff). A channel is *available* when its switch is on and it has a way out: its **server** when the
operator named one (`SMTP_HOST`, `ROCKETCHAT_URL`: non-secret, so the API can tell the account section
too), otherwise, with `APP_ENV` development or test, the **log transport**, which logs the message and
keeps the last 200 in memory (`transports.SENT`, what the tests read). In production a channel switched
on without a server stays unavailable. Configuration and the Helm chart: [Deployment](./deployment#notifications-by-mail-and-rocket-chat).

- **Mail** (`notify/smtp.py`, stdlib `smtplib` + `email.message.EmailMessage`): STARTTLS (default),
  implicit TLS or none, certificates checked against the system store; login only with
  `SMTP_USERNAME`. Headers are built by `EmailMessage`, whose policy refuses a line break in a header:
  nothing typed can add one (the subject is also cleaned by `render`). Every notification mail has a
  plain-text and an HTML part, `List-Unsubscribe` and `List-Unsubscribe-Post: List-Unsubscribe=One-Click`
  (RFC 8058), `Auto-Submitted: auto-generated`. Guard `test_mail_goes_out_by_smtp_with_a_one_click_unsubscribe.py`
  against an in-process SMTP server (`tests/notify_fakes.py`).
- **Rocket.Chat** (`notify/rocketchat.py`, `httpx`): the bot's personal access token in `X-User-Id` /
  `X-Auth-Token`; `POST /api/v1/im.create {username}` opens the direct room, `POST
  /api/v1/chat.postMessage {roomId, text}` posts the escaped Markdown. Redirects are not followed; an
  error names the call and the server's error code, never the token. Guard
  `test_rocketchat_messages_go_to_the_persons_direct_room.py` against an in-process REST server.
- **Only the worker sends**, so only the worker needs the credentials (`SMTP_PASSWORD`,
  `ROCKETCHAT_BOT_TOKEN`, each also as `_FILE`); in the Helm chart they are a Secret of their own mounted
  into the worker container only (`test_notification_credentials_reach_only_the_worker.py`,
  `scripts/check-chart.sh`). Hosts come from operator configuration only: no user-controlled egress.
- No new dependency: stdlib and `httpx` (already used), Apache-compatible.
