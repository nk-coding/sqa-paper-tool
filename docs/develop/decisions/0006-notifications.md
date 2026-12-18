# ADR 6: Notifications on comments, mentions, suggestions and claims

Status: accepted (2026-12-18). The choices in "Decided by the user" were made that day, and the user
accepted the whole record the same day, with one change: external messages **do** carry the text
(decision 7, §7). **All three phases are built** (2026-12-18); mail and Rocket.Chat ship switched off.
How it works is described in docs/develop/notifications.md, its operation in docs/develop/deployment.md
("Notifications by mail and Rocket.Chat") and its use in docs/guide/notifications.md.

## Context

People asked to hear about what happens in their projects without keeping the app open: new
comments and replies, being mentioned, suggestions and claims. Delivery should go to an e-mail
address or to Rocket.Chat (through a bot account), be **debounced**, and be configured partly in the
project settings and partly in the account. Both external channels stay **switched off** on the
deployed instance for now, but should be built as far as possible.

What exists to build on:

- **Every review write goes through one place per kind** with a `Who` (user, token, share link,
  guest name): `writing/comments.py` (`create_thread`, `add_comment`, `set_resolved`),
  `writing/suggestions.py` (`create`, `accept`, `reject`), `writing/claims.py`, `writing/groups.py`
  (`sign_off`, `revoke`). Each already ends in `_ext.publish(…)`.
- **Project events** (`projects/events.py`, `NOTIFY project_events` → SSE) are per process and lossy
  by design (a subscriber gets `access`/resync when it missed some). They tell open browsers to
  reload; they are not a record of what happened.
- **The worker** already runs a polling loop with `FOR UPDATE SKIP LOCKED` jobs (`jobs.py`) and an
  hourly `housekeeping.run_due()`.
- **Users** have `email` (copied from the OIDC claims at every sign-in, `auth/provisioning.py`;
  `email_verified` is not stored) and a `username` from the same directory.
- **Comments have no mentions** and threads have **no deep link** (there is `?item=` for paper
  items only).
- Automatic archiving (built alongside this ADR) leaves one hook for a "will be archived soon" notice.

## Decided by the user (2026-12-18)

1. **Events**: comments and replies, @mentions (new), suggestions and claims. *Not* file changes or
   builds.
2. **Per project, each member picks their own watch level** in the project settings: *All activity*,
   *Participating and @mentions* (default), *@mentions only*, *Off*. No owner-imposed defaults.
3. **Debounce as a quiet-period bundle**: events for one user and project collect; one message goes
   out when nothing new arrived for ~10 min, at the latest ~1 h after the first. Mentions use a
   short window (~2 min). In the account each user picks per channel: *soon* (the bundle),
   *hourly digest*, *daily digest*, or *off*.
4. **Addresses are prefilled, editable and verified**: mail defaults to the directory e-mail; a
   different address is confirmed by a link sent there. Rocket.Chat: the user enters their RC
   username; the bot sends a DM with a code to enter in the app.
5. **An in-app inbox** (bell) as well. It works while both external channels are off, and it is the
   record the external messages are built from.
6. **ADR first**, built after this one is accepted.
7. **External messages carry the text** of the comment, reply, suggestion or claim ("without the
   text this feature is not useful enough"), and **only regular signed-in project members** receive
   anything: never share-link visitors, signed in or not.
8. Defaults as proposed: *Participating and @mentions*; cadence *soon*; daily digest at 08:00
   Europe/Berlin.
9. The directory e-mail counts as verified; only a typed-in address gets a confirmation link.

## Decision

### 1. A durable record, written in the same transaction

Notifications are **not** derived from the lossy project events. Each producer calls
`notify.record(conn, who, kind, project_id, target, recipients_hint)` next to its `_ext.publish`,
inside the same transaction as the write: if the comment commits, its notification exists; if it
rolls back, there is none.

```
notification_events  id, project_id, kind, actor_user_id NULL, actor_label, via ('user'|'token'|'guest'),
                     target_type ('thread'|'suggestion'|'claim'|'group'|'project'), target_id,
                     file_path NULL, snippet NULL, created_at
notifications        id, event_id → notification_events, user_id → users, reason
                     ('mention'|'participant'|'watching'), read_at NULL, created_at
                     UNIQUE (event_id, user_id)
```

Fan-out happens at record time (a project has tens of members, not thousands). One recipient gets
one row per event, with the strongest reason (mention > participant > watching).

| kind | who is a *participant* |
|---|---|
| `comment.thread` (new thread) | — (watchers only) |
| `comment.reply` | thread author and everyone who wrote in the thread |
| `comment.resolved` / `comment.reopened` | thread author and everyone who wrote in the thread |
| `comment.mention` | (the mentioned member; reason `mention`) |
| `suggestion.created` | — (watchers only) |
| `suggestion.accepted` / `suggestion.rejected` | the suggestion's author |
| `claim.created` | — (watchers only; agent-recorded statements are *not* claims and stay silent) |
| `claim.reviewed` (a person sets verified / disputed) | the claim's creator |
| `group.signed_off` / `group.revoked` | the group's creator and earlier signers |
| `project.auto_archive_soon` | the owner (always; not affected by the watch level, see §7) |

Rules that hold for every kind:

- **The actor is never notified** of their own action. An agent token acts as its user, so the user
  is the actor; the record says `via = 'token'` and the message reads "Anna (via agent)". A share-link
  guest is the actor `actor_label` = their guest name; guests never *receive* anything (no account).
- **Only regular members receive** (decision 7). Recipients are accounts with a `project_members` row
  at record time; access through a share link, even by a signed-in account, never makes anyone a
  recipient. The delivery step drops anyone who is no longer a member (or is disabled) when it sends.
- **Watch level decides**: *All* gets `watching`, `participant` and `mention`; *Participating* (default)
  gets `participant` and `mention`; *Mentions* gets `mention`; *Off* gets nothing.

### 2. Mentions

`@username` in a comment body (the same directory usernames people sign in with; the user list is
not secret, ADR 3 threat model). The comment box offers an autocomplete of the project's members
after `@`. On save the server resolves mentions **only against project members**; anything else stays
plain text. Mentions are stored (`comment_mentions (comment_id, user_id)`) so an edit that adds a
mention notifies only the newly mentioned person, and an edit cannot re-notify the same one.
In the UI a resolved mention renders as a pill with the display name.

### 3. Watch level

`project_members.notify_level text NOT NULL DEFAULT 'participating'` (`all | participating |
mentions | off`). It lives on the membership, so leaving a project drops it. The project settings
dialog gets a section **Notifications** (bell icon) visible to every member, with a `RadioGroup` of
the four levels and a line saying where messages go ("in the app; by mail to a@b.c, soon"), with a
link to the account section. Changing it is the member's own business: no owner override.

### 4. In-app inbox

- A **bell** in both rails' bottom group (above the settings gear), icon only with a tooltip, and a
  small unread dot (count in the tooltip). It opens a popover list: rows with actor, what happened,
  project, file, relative time, unread rows marked by weight; a row opens the target and marks it read;
  *Mark all as read* in the header. Filter: *Unread* / *All*.
- **Deep links** become a prerequisite: `?thread=<id>`, `?suggestion=<id>`, `?claim=<id>`,
  `?group=<id>` in a project route open the file (or the Verify view) and focus that card in the
  review margin. The same links go into mails and chat messages.
- **Freshness**: the list reloads when the popover opens, when the window regains focus, and every
  60 s while visible. No new SSE stream in phase 1 (a per-user channel can come later if this
  is not enough).
- The inbox shows a short **snippet** of the comment (first ~140 characters); it is inside the app,
  shown only to members who can read that comment anyway.
- Retention: read notifications older than 90 days and all older than 180 days are deleted by the
  hourly housekeeping.

### 5. Channels, addresses and verification

```
notify_channels  user_id, channel ('mail'|'rocketchat'), address, verified_at NULL,
                 cadence ('soon'|'hourly'|'daily'|'off') DEFAULT 'soon', daily_hour int DEFAULT 8,
                 timezone text DEFAULT 'Europe/Berlin',
                 code_hash NULL, code_expires_at NULL, code_attempts int, codes_sent_today int
                 PRIMARY KEY (user_id, channel)
```

Account settings get a section **Notifications**: one block per channel with address, status
(*verified* / *waiting for confirmation* / *not enabled on this server*), cadence and, for daily, the
hour.

- **Mail.** Prefilled with the directory e-mail, which counts as verified: the directory is the
  institute's, and the address is replaced at every sign-in anyway. If the directory e-mail changes,
  the channel's address follows unless the user typed their own. A typed address is sent a
  confirmation **link** (random token, stored hashed, valid 24 h, single use); it is used only after
  the link is opened while signed in as the same user.
- **Rocket.Chat.** The user types their RC username (prefilled with their sign-in username, which is the
  same directory). The bot sends a DM with a **6-digit code** (hashed, valid 15 min, at most 5
  attempts); typing it into the account section verifies the channel.
- **Abuse limits**: at most 5 confirmation messages per user per day, so the app cannot be used to
  send mail or DMs to arbitrary people. Changing an address clears `verified_at`.
- **The API never sends.** Confirmation messages are queued like notifications and sent by the
  worker, so only the worker holds SMTP and Rocket.Chat credentials (§8).

### 6. Debounced delivery

The worker gets a **delivery sweep** every 60 s (its own interval, not the hourly housekeeping).
`notification_deliveries (id, user_id, channel, project_id NULL, notification_ids uuid[],
status ('pending'|'sent'|'failed'|'skipped'), attempts, next_attempt_at, error, created_at,
sent_at)` records what was sent.

Per user and verified, enabled channel:

| cadence | a bundle is due when | one message covers |
|---|---|---|
| soon | the newest undelivered notification is ≥ 10 min old (≥ 2 min if it contains a mention), or the oldest is ≥ 60 min old | one project |
| hourly | at the top of the hour, if any are undelivered | all projects |
| daily | at `daily_hour` in the user's time zone | all projects |

- A notification already **read in the app** before its bundle is due is left out; a bundle with
  nothing left is not sent. People who work in the app get no mail about what they have just seen.
- Rows are claimed with `FOR UPDATE SKIP LOCKED`, so several workers do not double-send.
- Failed sends retry with backoff (1, 5, 30 min, 2 h, 12 h), then `failed`; the in-app inbox is
  unaffected. A channel failing 5 bundles in a row is paused and the account section says why.
- Caps against noise from untrusted editors (ADR 3): at most 12 external messages per user per hour
  across all projects; past that, notifications wait for the next due bundle. Many events in one
  bundle are summarised ("Anna, Ben and 3 others replied in 7 threads").

### 7. What an external message contains

**Who, what, where, the text, and a link** (decision 7). Example:

> **Example project**: 3 updates
>
> **Anna** replied to a comment in `sections/intro.tex`:
> > I think we need a second baseline here, see Table 2 of the arXiv paper.
> Open → link
>
> **Ben** mentioned you in `main.tex`: "@carla can you check the claim about recall?" → link
>
> Your suggestion in `related.tex` was **accepted** by Carla → link
>
> Change what you receive: link to Notifications in the account settings.

- **Text included**: comment and reply bodies, a suggestion's replacement text and rationale (as
  the recipient may see them in the app), a claim's text, a review note. Each is cut at 1,000
  characters with "… (continued in the app)".
- **Never included**: paper content (evidence quotes, item text, figures), file contents beyond the
  item's own text, anything a recipient could not read in the app themselves. A suggestion whose
  rationale is withheld from the recipient (`suggestions._withheld`) stays withheld.
- This is a **deliberate exception** to "nothing but identifiers and titles leaves the house"
  (CLAUDE.md, Invariants), decided by the user on 2026-12-18: comments may quote confidential
  papers, and the mail server and the Rocket.Chat instance are separate services. The exception is
  limited to these messages, to regular members, and to the text of the review item itself.

`project.auto_archive_soon` goes to the owner 7 days before an automatic archive, through every
verified channel, regardless of watch level (it is about the project, not the review), at most once
per quiet period.

### 8. Transports and configuration

One small interface, `notify/transports.py`: `send(address, message) → None | raise`.

| transport | how | config (all off by default) |
|---|---|---|
| `mail` | stdlib `smtplib` + `email.message.EmailMessage` (plain text and a simple HTML part), STARTTLS or implicit TLS, optional auth; `List-Unsubscribe` with a signed one-click link that sets the channel's cadence to off | `NOTIFY_MAIL_ENABLED=false`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_TLS=starttls\|ssl\|none`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `NOTIFY_MAIL_FROM` |
| `rocketchat` | REST with the bot's personal access token (`X-User-Id`, `X-Auth-Token`): `im.create` with the username, then `chat.postMessage` to that room (via `httpx`) | `NOTIFY_ROCKETCHAT_ENABLED=false`, `ROCKETCHAT_URL`, `ROCKETCHAT_BOT_USER_ID`, `ROCKETCHAT_BOT_TOKEN` |
| `log` | writes the rendered message to the log and keeps it in memory; the transport for development and tests | used when `APP_ENV` is `development`/`test` and a channel is enabled without a server |

- `GET /api/auth/config` (or the account endpoint) tells the UI which channels are enabled; disabled
  ones show *not enabled on this server* and cannot be verified, but notifications keep collecting
  in the app.
- **Hardening**: subjects and headers are built only through `EmailMessage` (no string
  concatenation; control characters stripped, titles cut to 120 characters); Rocket.Chat text escapes
  Markdown and link syntax in names, titles and paths; every link is built from `PUBLIC_BASE_URL` and
  an id, never from stored text; the RC and SMTP hosts come from operator config only, so
  there is no user-controlled egress.
- **Secrets** sit only in the worker's environment: in the Helm chart a separate secret mounted only
  into the worker (with `worker.mode=sidecar` that is the app pod; the chart's notes say so) and a
  NetworkPolicy egress rule for the SMTP/RC host when the channels are enabled. `.env.example`
  documents every key without values.
- Licences: stdlib and `httpx` only; no new dependency.

### 9. Agent parity and the API

- Producers are shared, so **comments, suggestions and reviews made by agents notify people** like any
  other.
- The watch level route (`PUT /api/projects/{id}/notify-level`) is a person's delivery preference:
  its row in `agent_parity.py` is *excluded*, reason "a token has no inbox; the setting belongs to the
  person", with a guard that tokens are refused.
- Inbox and channel routes live outside projects (`/api/me/notifications…`, `/api/me/notify-channels…`),
  behind `current_user`; tokens cannot reach them.
- The confirmation link is a signed-in page; the one-click unsubscribe route is the only new
  `public` route (signed token, changes only that channel's cadence), added to the route guard's
  list.

## Phases

1. **Record and inbox**: tables, producers in comments/suggestions/claims/groups, mentions with
   autocomplete and pills, watch level in project settings, deep links, bell and inbox, retention.
   Useful on its own while mail and RC are off.
2. **Delivery pipeline**: channels table, account section, verification flows, delivery sweep with
   debounce, caps, retries, message rendering, `log` transport. Fully testable without a server.
3. **Transports**: SMTP and Rocket.Chat, config, Helm (secret, NetworkPolicy), operator docs.
   Shipped switched off; switching on is setting the variables.

Each phase ships with its guards, for example
`test_the_actor_is_not_notified_of_their_own_comment.py`,
`test_a_mention_of_a_non_member_notifies_nobody.py`,
`test_a_notification_read_in_the_app_is_not_mailed.py`,
`test_an_external_message_carries_no_paper_content.py`,
`test_a_share_link_visitor_is_never_a_recipient.py`,
`test_an_unverified_address_receives_nothing_but_its_confirmation.py`,
`test_tokens_cannot_change_a_members_watch_level.py`.

## Consequences

- People get in-app notifications immediately after phase 1; mail and chat only need configuration
  once the institute provides an SMTP relay and an RC bot account.
- Review text now leaves the app by mail and chat, to members only; the house rule carries this
  one exception (CLAUDE.md).
- Every review write path gains one call; a new review kind must decide its notification kinds
  (a guard lists the producers next to `_ext.publish` callers in `writing/`).

## Alternatives considered

- **Build notifications from the project event stream** (`NOTIFY project_events`): lossy and per
  process; a worker restart would lose events. Rejected.
- **Compute notifications at delivery time** from comments/suggestions tables: no record of what
  was already delivered or read, and hard to bundle. Rejected.
- **A notification library** (Apprise and similar): more transports than we need and a new
  dependency for two simple HTTP/SMTP calls. Rejected.
- **Owner-set project defaults**: decided against (decision 2); every member decides for
  themselves.
