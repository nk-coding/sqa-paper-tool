# Accounts and sign-in

Two ways to sign in, chosen by `AUTH_MODE`: `local` (username + password; the default for
development and tests), `oidc` ("Sign in with SQA" via the institute Keycloak) or `both`. Either way
the result is the same server-side session; share-link guests and agent tokens do not sign in and are
unaffected by the mode.

The Helm chart picks the mode with `auth.mode`, and it stays `oidc` by default — a shared install
should keep accounts in Keycloak and store no password of its own. `local` exists for an instance
with no realm to point at (a test or demo install): it needs none of the `oidc` block, and because
the bootstrap password is then the only way in at all, the chart refuses to render `local` without
`secret.adminPassword`. `both` keeps every OIDC requirement of `oidc`.

- **Local accounts**: passwords hashed with argon2id plus a server pepper
  (`SECRET_PEPPER`). The first account is created with `sqa-papers create-admin` or from
  `ADMIN_USERNAME`/`ADMIN_PASSWORD`; administrators create further users. With
  `AUTH_MODE=oidc` the password form answers 403 (`local_login_disabled`) unless
  `EMERGENCY_LOCAL_ADMIN=true`, which reopens it for local **admin** accounts only (anyone else
  gets the wrong-password answer) — the door for when Keycloak is down; the backend logs a warning
  while it is on.
- **Sessions** are server-side: the browser holds an opaque cookie (`SESSION_COOKIE`), the
  database only its sha256. Lifetime `SESSION_DAYS`. The cookie is `Secure` whenever
  `PUBLIC_BASE_URL` is https and always with `APP_ENV=production` (see *Transport security*).
- **Roles**: `admin` (users, all tokens' logs, jobs) and `member`.
- **Sign-in limiter** (`auth/ratelimit.py`): `LOGIN_ATTEMPTS_PER_15MIN` failed password sign-ins per
  client address and per username in a sliding 15-minute window, in memory per process. Each attempt
  is checked and counted in one step under a lock (concurrent guesses cannot all pass a check made
  before any was counted); a successful one gives its count back and clears its username. The client
  address is the peer, unless the peer is listed in `TRUSTED_PROXIES` (IPs or CIDR ranges, default
  none): then the right-most `X-Forwarded-For` entry that is not a trusted proxy. Behind the Helm
  chart's in-pod nginx the peer is always 127.0.0.1, so list it and the ingress controller's pod
  range (`config.trustedProxies`), else every sign-in shares one address. nginx adds a coarse
  `limit_req` on `/api/auth/` (docs/develop/deployment.md). Guard
  `test_the_login_limiter_counts_atomically_and_trusts_only_configured_proxies.py`.
- **Agent tokens** (`sqa_pat_<prefix>_<secret>`) are created inside a project
  (`/api/projects/{id}/tokens`, role ≥ editor) and belong to a user and that project
  (`api_tokens.project_id`). They act as their user, only in that project, with the user's current
  role there (leaving the project ends them). The secret is shown once and stored hashed; tokens
  have scopes (`read`, `register`, `verify`, `projects:read`, `projects:write`, `git`), optional
  expiry, `last_used_at` and can be revoked by their user or the project owner. `GET /api/tokens`
  lists a user's tokens across projects read-only. User-wide tokens from before the
  reorganisation were revoked by migration 009 and are rejected.
- **Personal git tokens** (`sqa_git_<prefix>_<secret>`) are a person's own login to git, for all their
  projects and for nothing else ([below](#personal-git-tokens)).
- **Closed by default**: route modules import their gate from `sqa_papers.api.deps`:
  `current_user`, `require_admin`, `agent_principal` + `require_scope("read"|"register"|"verify")`,
  or `public` (only `/api/health`, `/api/auth/{login,logout,config}` and
  `/api/auth/oidc/{login,callback}`, the code exchange of git's browser sign-in
  `/api/git/signin/token`, and the signed one-click unsubscribe of notification mails
  `/api/notify/unsubscribe`, [notifications](./notifications.md)). A guard test walks all
  routes and fails on an unguarded one. FastAPI 0.167 wraps included routers, so
  `app.routes` holds no `APIRoute`s — walk them with `sqa_papers.api.app.api_routes(app)`.
- The caller is also available as a context variable (`auth.models.current_user_var`,
  `current_principal_var`) for audit columns such as `created_by`.
- **Visibility** (`access.visibility`): the project
  owns everything. A user sees a paper iff they are a member of a project that holds it (any
  role); share-link guests and tokens all papers of their project (guests never open a paper's
  reader or PDF; tokens read confidential ones only as capped excerpts, decision 2026-12-11, ADR 10). Members
  with role ≥ editor add and remove project papers and flip *confidential*. Chats and reports
  belong to a project and are private to their owner unless shared with the project's members.
  There is no global library and no paper visible to everybody.

## Personal git tokens

[ADR 13](decisions/0013-personal-git-tokens). `auth/git_tokens.py`, `auth/git_signin.py`, routes in
`api/routes/git_login.py`, all for a signed-in person's session except the code exchange.

- **Stored** in `api_tokens` with `kind = 'git'` (migration 043), no project, scope `git`, always an
  expiry (a CHECK holds all three); hashed like agent tokens. 180 days by default, at most 365, at most
  20 active ones per person (agent tokens are counted apart).
- **They open only `/git/`.** `tokens.principal_for_token`, which REST and MCP use, takes only
  `kind = 'agent'` tokens that have a project. `gitrepo.access.by_personal_token` looks up the person's
  membership on every request, so a role change or removal holds at once. The user name git sends is
  ignored (helpers send `OAUTH_USER` or `oauth2`).
- **404 for a project the person cannot open**, the same as for one that does not exist: on 401 git
  would delete the saved login, which still works for the other projects. Revoked, expired and unknown
  tokens and disabled accounts get 401, so git asks again.
- **Attribution**: `git_pushes` records person and token; the history shows the person, without
  "(agent)".

**Browser sign-in** (authorization code flow with PKCE, for git credential helpers):

1. The helper opens `/authorize-git?…` in the browser. Signed out, the person goes through `/login`
   and comes back.
2. The page has the server check the request (`POST /api/git/signin/check`): the one client id, `S256`,
   and a redirect to `http://` on `127.0.0.1`, `[::1]` or `localhost`. Anything else is refused, so a
   code never leaves the computer.
3. *Allow* (`POST /api/git/signin/decide`; session and [origin check](#origin-check)) stores the
   hash of a one-time code for five minutes (`git_signin_codes`) and sends the browser to the helper.
4. The helper trades code and PKCE verifier for a token (`POST /api/git/signin/token`, public, RFC 6749
   answers, `no-store`). Every attempt uses the code up.

`GET /api/git/setup` gives the addresses for the copyable `git config` commands
(`frontend/src/lib/gitLogin.ts`). They carry the settings of both Git Credential Manager and
git-credential-oauth, scoped to the host.

Guards: `test_a_personal_git_token_opens_all_projects_of_its_owner.py`,
`test_a_personal_git_token_opens_no_api_and_always_expires.py`,
`test_a_browser_sign_in_gives_a_git_client_one_token_and_only_on_this_computer.py`,
`theGitSetupHintStaysAwayOncePerBrowser.test.ts`,
`git-signs-in-through-the-browser-once-for-every-project.spec.ts`.

## Who is external

One definition ([ADR 3 §1](decisions/0003-untrusted-editors#_1-one-definition-of-external),
`access.common.is_external`): a caller is **external** when it is an agent token, **or came
through a share link**, or nobody is signed in. Only signed-in project members (and the project chat
acting for one) are internal. Everything that withholds confidential content or gates an internal
feature asks this one function, through `Who.is_external` / `Who.is_guest` (writing),
`access.common.Viewer.external`, `ProjectViewer.external` / `.is_guest`, the sources service's
`viewer_of` and `access.visibility`.

- **Resolution order** (`projects.access.resolve`): a bearer token; else a session of a **member**
  (the membership role, even when a share token is sent too); else a share token. A signed-in
  account that is not a member and sends a share token gets a viewer with the link's role, its
  `user` and the link's `share_link_id`: a **guest** of that link (`access.common.is_guest`).
- **Guests** (share links, signed in or not) see only open papers and sources, get evidence as
  addresses without item text, no checker verdict or agent rationale, the filtered `sqa-refs.bib`
  (raw route, zip, search; never the live room), no validation report, and none of the uncapped
  internal checks (`/claims/{id}/verify`, `/suggest-evidence`, `/check`). On the access-layer path
  (`visibility.visible_ids_sql`) a guest sees the link project's open papers; only tokens are checked
  for their user's membership.
- **Only people** verify and sign off or revoke groups: `Who.is_person` (not
  external, `origin = 'user'`, so neither guests, tokens nor the chat agent), checked by
  `review.require_person`. Guests never manage validation groups or change sources and papers.
- **Attribution**: `access.common.origin_of` gives `token`, `guest` for every share-link visitor,
  else `user`. A signed-in guest's edits, comments and claims are stored with origin / `created_via`
  `guest`, its `user_id` (the account stays the author, git snapshots name it) and the
  `share_link_id`. `guest` is one of the values the existing CHECK constraints allow
  (`ydoc_updates.origin`, `claims.created_via`, …), so no migration was needed; `origin` is recorded
  only, and no access decision reads it except `is_person` refusing the chat agent (`agent`).
- **Through what** (ADR 3 §9, migration 023): every comment and thread (`token_id`,
  `share_link_id`), every resolution (`resolved_token_id`, `resolved_share_link_id`), every
  suggestion (`token_id`, `share_link_id`) and every decision on one (`decided_token_id`,
  `decided_share_link_id`) records the agent token or share link it came through. A token's
  suggestion is `author_kind = agent` on every path, REST included (`writing.suggestions.create`).
- **Guest names**: an anonymous share-link visitor's guest name may not equal the display name or
  username of a project member (case-insensitive): 409 `guest_name_taken`
  (`projects.access._via_share`). Cursors and presence show guests as "Name (guest)", tokens as
  "Name (agent)" ([Live editing → Presence](./live-editing#presence)). `GET /members` gives
  share-link visitors `[{display_name}]` only, no user ids, usernames or roles.
- Guard for attribution: `test_every_comment_suggestion_and_decision_records_the_token_or_link_it_came_through.py`.
- Guard: `tests/test_a_signed_in_stranger_with_a_share_link_is_a_guest.py` runs the guest rules for
  viewer, commenter and editor links with a session as well as anonymously and compares the answers.

## Invitations

[ADR 3 §11](decisions/0003-untrusted-editors#_11-members-join-by-invitation-search-stays-as-it-is):
nobody becomes a member without saying yes.

- The owner invites (`POST /api/projects/{id}/invitations` `{user_id, role}`, session only): a row in
  `project_invitations` (project, invitee, role, inviter, `created_at`; one per project and user,
  inviting again replaces it). `PUT /members/{user_id}` only changes the role of an existing member
  (404 `not_a_member` otherwise), so there is no way to add someone directly.
- Only accepting (`POST /api/invitations/{id}/accept`, the invitee's session) inserts the
  `project_members` row. Access never reads `project_invitations`: a pending invitee is a stranger
  (404 on every project route, no project in their list). Decline and the owner's withdraw delete
  the row; so does accepting. Someone else's invitation id answers 404.
- Agent tokens neither invite (inviting widens access, like adding a member did) nor answer
  (accepting is the person's own decision; `/api/invitations` takes a session only), listed as
  `project.invitations` in [agent parity](agent-parity). Share-link guests get neither.
- Member search (`member-candidates`, owner, session only) matches the query (≥ 2 characters)
  anywhere in the user or display name, exact and prefix user-name matches first, at most ten enabled users who are
  neither members nor invited, and only id, user name and display name. The directory lists every
  user anyway; hiding names would only make inviting harder.
- Existing memberships stayed as they were (no migration into invitations).
- Guards: `tests/test_people_join_a_project_only_by_accepting_an_invitation.py`,
  `tests/test_projects_member_candidates_reveal_only_names_to_owners.py`.

## Share links

[ADR 3 §4](decisions/0003-untrusted-editors#_4-share-links), `projects/share.py`, routes in
`api/routes/projects.py`. Members with the editor or owner role manage links (never tokens or guests).

- **Who creates what:** only the owner creates `editor` links (anonymous edit and `git push`);
  editors create `viewer` and `commenter` links (403 `forbidden` otherwise).
- **Every link expires:** `expires_days` is 1 to `share.LINK_DAYS` (30), default 30; there is no
  link without an expiry any more (`expires_at` is `NOT NULL`). **Renew**
  (`POST …/share-links/{id}/renew`) makes a link valid for 30 days from now again, also after it
  expired; a revoked link stays revoked (409). The owner renews every link, an editor only the view
  and comment links they created (403 otherwise).
- **Migration 021** gave every existing link without an expiry `created_at + 30 days` or
  `now + 30 days`, whichever is later (in practice: 30 days from the upgrade), and cut links valid for
  longer than that to `now + 30 days`.
- **Removing or demoting a member** (`PUT`/`DELETE …/members/{user_id}` with a lower role or none)
  revokes every active link that member created (`share.revoke_links_of_member`), and each revoked
  link publishes the internal `access` event, so open websockets and event streams of its guests
  re-check and end (docs/develop/live-editing.md). A promotion or the same role keeps the links.
- **The list** shows each link's creator (`created_by`, `created_by_name`) and whether the caller
  may renew it (`renewable`); revoking stays with every link manager.
- Guards: `tests/test_only_owners_create_edit_links_and_every_share_link_expires.py`,
  `tests/test_projects_revoked_access_ends_live_connections.py` (removing a link's creator closes
  its websocket).

## Guest quotas and model call limits

[ADR 3 §10](decisions/0003-untrusted-editors#_10-guests-may-trigger-work-under-per-link-quotas),
`hourly_limits.py`. Counters live in the database (`usage_events`, migration 021: one row per
counted action, pruned after the window), so every API process and replica sees the same
allowance; check and count happen under a transaction-scoped advisory lock. Refusals are HTTP 429
with `Retry-After` (seconds until the oldest counted action leaves the hour); the UI shows the
error code's translated message.

| Who | What | Allowance | Code |
|---|---|---|---|
| a share link (all its holders together, signed in or not) | new builds (`POST …/compile`; reused or awaited builds are free) | `LINK_COMPILES_PER_HOUR` = 20 an hour | `link_quota_exceeded` |
| a share link | queued claim checks (`POST …/verify/check`; a sweep already queued is free, a refused one is not queued) | `LINK_CHECKS_PER_HOUR` = 5 an hour | `link_quota_exceeded` |
| a member (per user, all projects) | synchronous model calls: `POST …/claims/{id}/check`, `…/verify`, `…/suggest-evidence` | `USER_MODEL_CALLS_PER_HOUR` = 60 an hour | `model_rate_limited` |

Members and agent tokens keep their own limits otherwise: the build cooldown below editor
(`builds.service.VIEWER_MIN_INTERVAL`), `VERIFY_PER_HOUR` for `verify_claim`, `ASK_PER_HOUR` for `ask_paper`, the upload
allowance (`access/project_tools/limits.py`). `POST …/verify/check` stays open to commenter
guests (the sweep runs server-side and its results reach guests only through their claim view), so
it is counted against the link rather than closed. Automatic builds after a source change
(`builds.auto`) are not counted. Guard:
`tests/test_share_link_guests_compile_and_check_within_an_hourly_quota_per_link.py`.

## Sign in with SQA (OIDC)

`auth/oidc.py`, `auth/provisioning.py`, `api/routes/auth_oidc.py`; guards `tests/test_oidc_*.py`
against a fake provider (`tests/oidc_fake_provider.py`: discovery, JWKS with a generated RSA key,
token and userinfo endpoints behind `httpx.MockTransport`).

- **Flow**: Authorization Code with PKCE (`S256`) as a **confidential** client.
  `GET /api/auth/oidc/login?next=/p/…` reads the discovery document of `OIDC_ISSUER` (cached 1 h;
  its `issuer` must match), and redirects to Keycloak with `state`, `nonce` and the PKCE
  challenge. Those three values and `next` travel in a 10-minute cookie `sqa_oidc` (HttpOnly,
  SameSite=Lax, path `/api/auth/oidc`) signed with an HMAC key derived from `SECRET_PEPPER`.
  `GET /api/auth/oidc/callback` checks `state` against the cookie, exchanges the code at the
  token endpoint (HTTP Basic client secret + verifier, httpx), and validates the **ID token**:
  signature against the issuer's JWKS (asymmetric algorithms only, cached, an unknown `kid`
  refetches at most every 30 s), `iss`, `aud` contains `OIDC_CLIENT_ID` (`azp` must be the
  client when present or when there are several audiences), `exp`/`iat` (30 s leeway) and
  `nonce`. With `OIDC_USERINFO=true` the userinfo claims (same `sub`) are merged in. Unlike
  llm-proxy (ADR-0011, claims only via userinfo over TLS) we always verify the ID token: the
  chart may run over plain HTTP, where only the signature vouches for the claims.
- Failures redirect to `/login?error=oidc_<code>` (`state`, `exchange`, `token`, `provider`,
  `denied`, `disabled`, `account`); the reason is logged, the page shows a generic message.
  `next` is only followed when it is a same-site path.
- **Accounts (JIT)**: found by `sub` (`users.oidc_subject`, migration 011; `auth_source` is
  `local` or `oidc`, OIDC accounts have no password, `email` is optional). Never linked to a
  local account by name or email: a taken `preferred_username` gets a `-2`, `-3` … suffix.
  Username, display name (`name`, else given + family name) and email follow Keycloak on every
  sign-in. Disabled accounts are refused. OIDC accounts cannot use the password form or change a
  password.
- **Admins** (as llm-proxy ADR-0003): with `OIDC_ADMIN_GROUP` set, members of that group in the
  claim `OIDC_GROUPS_CLAIM` (default `groups`; a dotted path such as `realm_access.roles` works,
  `/name` from "Full group path" matches `name`) become `admin`, everyone else `member`, on every
  sign-in: leaving the group demotes at the next sign-in. If the claim is **missing** altogether
  the role is left as it is, so a broken mapper cannot demote everybody. With it, a role set in the
  app lasts until the user's next sign-in.
- **Without an admin group** (`OIDC_ADMIN_GROUP` is optional): roles are managed in the app (Users
  page). A new OIDC account **becomes admin only while the instance has no admin who can sign in**,
  so somebody can hand roles out there; every other account starts as `member`. Enabled OIDC admins
  count; a local admin (e.g. the bootstrap `ADMIN_USERNAME`) counts only where the password form
  admits it (`AUTH_MODE=both`, or `EMERGENCY_LOCAL_ADMIN`), not in plain OIDC mode. Before, the first
  OIDC account was admin even in `both` mode with admins in place. Concurrent first sign-ins are
  serialised, so only one becomes admin (guard
  `test_oidc_without_an_admin_group_the_first_account_is_admin.py`). If the wrong person signed in first, or the last admin is gone, fix it on the
  server: `sqa-papers set-role <username> admin|member` (in the app pod).
- **Logout** ends the session. With `OIDC_LOGOUT=true`, `POST /api/auth/logout` also returns a
  `logout_url` (the provider's `end_session_endpoint` with `client_id` and
  `post_logout_redirect_uri=<PUBLIC_BASE_URL>/login`) and the browser goes there, ending the
  Keycloak session too; otherwise "Sign in with SQA" signs straight back in while Keycloak still
  knows the browser.
- `GET /api/auth/config` (public) tells the login page what to show: `{oidc, local, emergency}`.
- **Straight to the provider** (`frontend/src/lib/autoSignIn.ts`, guard
  `loginGoesStraightToTheProviderWhenItIsTheOnlyWayIn.test.ts`): when OIDC is the only method
  (`oidc` and neither `local` nor `emergency`), `/login` shows no lone button but replaces itself
  with `/api/auth/oidc/login?next=<next>` (`location.replace`, so Back does not land on a bouncing
  page; `next` as for the button). It shows the button instead when a redirect could loop:
  - `?error=…` in the URL (every callback failure comes back as `/login?error=oidc_<code>`);
  - an explicit sign-out in this tab: `auth.logout()` sets a sessionStorage mark before it calls the
    API, so it holds both for the in-app push to `/login` and for the provider's logout page that
    returns to `<PUBLIC_BASE_URL>/login` (`OIDC_LOGOUT`); clicking the button clears it;
  - an automatic redirect from this tab less than two minutes ago (sessionStorage time stamp), so
    a callback that succeeds without a usable session (e.g. a dropped cookie) cannot loop;
  - no sessionStorage at all (the marks cannot be kept, so the page stays).

  A session that simply ran out (401 → `/login?next=…`) does go straight back to the provider,
  which usually signs the user in again without a prompt.

### Keycloak client

In the realm (e.g. `sqa`) create a client:

| Setting | Value |
|---|---|
| Client ID | `sqa-paper-tool` (`oidc.clientId`) |
| Client authentication | **On** (confidential); copy the secret from *Credentials* into `secret.oidcClientSecret` |
| Authentication flow | Standard flow only (no implicit, no direct access grants) |
| PKCE method (*Advanced*) | `S256` |
| Valid redirect URIs | `<public URL>/api/auth/oidc/callback`, e.g. `http://<ip>/api/auth/oidc/callback` |
| Valid post logout redirect URIs | `<public URL>/login` (only with `oidc.logoutAtProvider`) |
| Web origins | `<public URL>` (or `+`) |
| Client scopes → dedicated scope → mapper | *Group Membership*, token claim name `groups`, Full group path **off**, add to ID token **on** (userinfo on, access token optional) |

Optionally create an admin group (e.g. `paper-admins`) and set `oidc.adminGroup` to its name.
Without one, the first person to sign in is admin (see above).

### Transport security

As llm-proxy ADR-0025: `APP_ENV` (`production` by default, `development`, `test`) plus
`ALLOW_INSECURE_HTTP` (default false). Plain-HTTP `PUBLIC_BASE_URL`, `OIDC_ISSUER`,
`OIDC_REDIRECT_URI` (and HTTP endpoints in the discovery document) are accepted only with
`APP_ENV=development|test` **and** `ALLOW_INSECURE_HTTP=true`; there is no implicit localhost
exception. Production refuses `ALLOW_INSECURE_HTTP=true` and `COOKIE_SECURE=false` and always
sets `Secure` cookies. `create_app()` (and `sqa-papers serve`) refuse to start on any violation
or on an incomplete OIDC setup (`config.transport_problems`). `scripts/dev.sh` exports
`APP_ENV=development ALLOW_INSECURE_HTTP=true`, the tests and e2e use `APP_ENV=test`.
Production also refuses an empty `SECRET_PEPPER` or the development default (`config.secret_problems`;
the hashes of passwords and agent tokens and the OIDC state-cookie key would be computable), and the
interactive API docs (`/api/docs`, `/api/openapi.json`; ReDoc is off everywhere) exist only with
`APP_ENV=development`: Swagger UI loads from a CDN into the app's origin (guard
`test_production_refuses_a_default_pepper_and_hides_the_api_docs.py`).

### Origin check

The session cookie is `SameSite=Lax`, which keeps it off cross-*site* requests but not off requests
from a sibling host under the same registrable domain. `api/origin.py` (`OriginCheck`, a pure ASGI
middleware, so it also sees websockets) therefore refuses every unsafe request (anything but GET,
HEAD, OPTIONS) and every websocket handshake that **carries the session cookie** unless its `Origin`
equals the origin of `PUBLIC_BASE_URL`: 403 `origin_mismatch`, or close code 1008 for a socket. A
missing or `null` Origin is refused too (browsers always send one there). Requests without the
cookie are not checked: agent tokens, share-link guests, git clients, the sign-in itself. In
development and test the loopback aliases of a loopback `PUBLIC_BASE_URL` count as well
(`localhost` ⇄ `127.0.0.1` ⇄ `[::1]`, same port), so the Vite dev server works under either name; open
it under the host of `PUBLIC_BASE_URL` otherwise (the Vite proxy keeps the browser's Origin). FastAPI's
`strict_content_type=True` is set explicitly: a JSON body must say `application/json`, so a plain
form post cannot reach a JSON route without a preflight. Tests: every `TestClient` request sends the
app's Origin (`tests/conftest.py`), live-socket tests pass `app_origin()`; guard
`test_cookie_writes_and_sockets_need_the_app_origin.py`.

The Helm chart has no `APP_ENV` value: `allowInsecureHttp: true` renders `APP_ENV=development`
and `ALLOW_INSECURE_HTTP=true` and prints a loud warning in the install notes; without it the
chart refuses to render HTTP URLs. That is the stop-gap for an install reachable only by IP.
Over plain HTTP on an IP, browsers treat the page as an insecure context: the **service worker**
(offline cache, see Deployment) is not registered and the **clipboard API** (copy buttons) is
unavailable; everything else works. Codes and cookies travel unencrypted, so use it only on a
trusted network and switch to a host name with TLS as soon as there is one.
