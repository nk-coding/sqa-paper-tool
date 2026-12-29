# ADR 13: One git login per person, through the browser

Status: accepted (2026-12-29); built ([Accounts and sign-in → Personal git
tokens](../auth#personal-git-tokens), [Git bridge → Smart HTTP](../git-bridge#smart-http)). User guide:
[Sharing → Git](../../guide/writing-sharing#git).

## Context

Pushing to a project worked, signing in to push was the hard part:

- The password was an agent token, and those belong to one project. Git saves one login per host, so the
  second project got the first one's token, answered 401, and git then deleted the saved login.
- Creating a token takes the editor role, so viewers and commenters, who may fetch, had no login at all.
- The way there was long: project settings, agent tokens, the right scope, copy, the exact user name.

mdeo-cloud solves this with user-wide tokens and a browser sign-in for git credential helpers. Its
approach is followed here, none of its code (EPL-2.0).

## Decision

1. **Personal git tokens** (`sqa_git_…`) belong to a person, not to a project. They open the
   repositories of all projects the person is a member of, with their current role in each, and nothing
   else: no REST, no MCP. So the rules for agents reading confidential papers are untouched.
2. **A push with one is the person's own** in the history, not "(agent)". Agents keep using project
   tokens; share links stay as they are.
3. **Browser sign-in**: OAuth authorization code flow with PKCE for Git Credential Manager and
   git-credential-oauth. Public client, loopback redirect only, no refresh tokens; the result is an
   ordinary personal token.
4. **Every token expires**, after 180 days by default (at most 365 for one made by hand). A leaked one
   reaches all of a person's projects; renewing is one click in the browser.
5. **A valid login without access to a project gets 404**, not 401, so git keeps it. The same answer as
   for a project that does not exist.
6. **The setup is copied, not typed.** *Git & history* shows the commands until the person chooses
   *Don't show again*. That is kept in the browser, not in the account: another computer needs them too.

## Not chosen

- **Working without any setup**, by posing as Gitea, whose sign-in the helpers know: misleading, and the
  helpers look for its pages at the root of the host, not under a path prefix such as `/paper`.
- **SSH**, **account passwords for git** (production has none), **creating a project by pushing**.
- **The device flow** for computers without a browser: a token pasted once covers them.

## Consequences

- Git's credential helpers save one login per host. Another git server under the same host name would
  share it.
- An agent on a computer where a person's git login is saved would push as that person. The setup texts for
  agents therefore reset the helper list first (`credential.helper=`).
