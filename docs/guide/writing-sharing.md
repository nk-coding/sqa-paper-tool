# Sharing, git and history

## Share links

**Share & members** in the project rail lists the members and, for members with the editor or
owner role, the share links: links that work without an account:

| Link | Guests may |
|---|---|
| **View** | read, compile, download PDF and ZIP, `git clone`/`fetch` |
| **Comment** | also comment and reply, like a member with the commenter role; the text stays read-only |
| **Edit** | also edit, suggest and accept edits, `git push` |

A link gives a guest the rights of a member with the same role (viewer, commenter, editor), but
never more than editor: managing members, share links and settings stays with members.

Only the owner creates **edit** links; editors create view and comment links. Give a link a label
(who gets it?) and optionally a number of days it stays valid: every link expires, after 30 days at
most (and by default). **Renew** makes it valid for another 30 days from today, also after it
expired; the owner renews every link, an editor the view and comment links they created. The link
and its git clone URL are shown **once**; only a hash is stored. The list shows who created each
link, when it was created, last used and when it expires. When a member is removed or gets a lower
role, the links they created are revoked. (Links from before this rule had no expiry; the update gave
them 30 days from the day it was installed.)

All holders of one link share an hourly allowance: at most 20 compiles that build something new and
5 claim checks an hour. Beyond that the app says so and when to try again.

A guest opening the link (`/s/…`) is asked for a name once; others see it next to the guest's
cursor and comments. Members who open a link keep their own role. Anyone else who opens it is a
guest of the link, **signed in or not**: a signed-in visitor uses their account name and stays the
author of what they write, but gets exactly what an anonymous guest of the same link gets (no
paper text or confidential source content, no verifying, no sign-off). A guest's rail has **Files**, **Search & replace**, **Review**, **Literature**, **Sources** and **Claims** only:
no chat, history, members, share links or settings.
Every request made with a share link is written to the audit log.

**Revoke** ends a link: every new request with it is refused at once, and open browser tabs
lose their live connections right away (at the latest within about 30 seconds). The same holds
when a member is removed; a member whose role drops below editor can keep reading, but their
edits are no longer accepted, without a reload.

### Guests and tokens are external

Share-link guests (whether or not they are signed in) and [agent tokens](./agent-tokens) count as
**outside the platform**, like an external agent, even on an edit link:

- **Confidential means the PDF and full text stay inside.** Guests and agent tokens see a
  confidential paper like any other — in the literature list, in `sqa-refs.bib`, as claim evidence —
  but never its PDF or full text; agent tokens read it in capped excerpts
  ([Agent tokens](./agent-tokens)), guests read no paper's text at all.
- **No paper text through claims**: they see a claim's status and its evidence as addresses
  and page positions, but not the item text or the verdict, and cannot run *Verify against the
  evidence* or *Suggest evidence* ([Claims](./writing-claims#guests-and-agent-tokens)).
- **Downloads** (ZIP) hold the same files for everyone, `sqa-refs.bib` complete, so a build outside
  the platform resolves every citation.

## Git

Every project is also a git repository. You can clone it, work locally, and push back.

**Clone URLs** (the History tab and the share dialog show them):

- Members: `https://<host>/git/<slug>.git`, signed in as yourself ([below](#sign-in-to-git)).
  Editors and owners may push; viewers and commenters only fetch.
- Share links: `https://<host>/git/s/<share token>/<slug>.git` needs no password; or use the
  plain URL with user name `share` and the share token as password. View and comment links
  fetch, edit links push.

### Sign in to git

*Git & history* shows **Set up this computer for git**: a few `git config` commands to copy and run once
on each computer. Your first clone or push then opens the browser, you click *Allow*, and git remembers
the login for all your projects, for 180 days. After that the browser opens once more.

- **What you need**: Git for Windows brings the helper (Git Credential Manager). On macOS and Linux,
  install Git Credential Manager or `git-credential-oauth`.
- **Don't show again** hides the commands in this browser only, so they are there on your next computer.
  You always find them under **Settings → Git access**.
- **No browser on that computer**, a server for example: create a token under **Settings → Git
  access** and enter it as the password when git asks. `git config --global credential.helper store` makes git
  remember it, in a plain file in your home directory.
- **End a login**: revoke it under **Settings → Git access**, for instance when a laptop is lost. A
  login only opens git, but for every project you are a member of.
- **Agents** get their own [agent token](./agent-tokens) with the scope `git`, for one project; it works
  with your user name as the user name.

**Clones leave the platform.** Every git clone contains the complete `sqa-refs.bib` and
`.sqa/claims.json` with every claim's evidence by address, confidential papers included (their PDF and
text stay in the platform). A clone made before 2026-12-20 did not list confidential evidence; pushing
from it removes none. Clones and ZIP downloads hold only the project's own files: the PDFs of the literature, confidential or
not, stay in the platform and are never part of either.

**The repository follows the live text.** The tool commits the live state about two minutes
after the first change that is not in git yet, and always right before a clone or fetch, so
you get the latest text. Commit authors are the members whose edits are included (further ones
as `Co-authored-by`); edits by guests are committed without a name of their own.

#### Bring an existing repository

While nobody has written in a project yet, it takes a repository with a history of its own. Create a
project (any template), open *Git & history*, copy the two commands shown there (`git remote add`,
`git push`) and run them in your repository. Your files replace the starter files, your history becomes the project's, and the
main file and engine are set from your sources. This works with a plain push until someone edits a file
or pushes.

**Push rules.**

- Only `main`, and only fast-forward: when the project changed since your last fetch, `git pull`
  first, then push.
- **Owners may force-push** (`git push --force`), also a repository with a different history. The project
  then holds the pushed files. What was there, edits not yet in git included, is kept on the server: *Git
  & history* lists it under *Before a force push*, where it can be restored, and owners can fetch it as
  `refs/backup/<n>`. Editors, and anyone using a share link, cannot force-push. Because the old state is
  kept, a force push does not erase something that should never have been in the project.
- `main` cannot be deleted; files over 20 MB and projects over 200 MB are rejected.
- Pushed changes to generated files (`sqa-refs.bib`) are ignored, as are symlinks and submodules.
- New text files (by name and UTF-8 content) become live documents, everything else binary.
  Deletes and renames are applied.

**Merging with live edits.** People may keep typing in the browser while you work locally.
After a push the tool merges your changes into the live text three-way, like `git merge`:
changes in different places are all kept. Where you and someone in the browser changed the
same lines differently, **your pushed version wins**; everyone with the project open sees a
warning bar naming the affected files (a click opens the file), so check those places after
pushing. The merged state is then committed on top of your push ("Merge live edits into push …"),
so `git pull` after pushing. Comments and claims are re-anchored after every push.

### Claims in git

The repository contains `.sqa/claims.json`, the project's claims: id, kind, cite keys, note,
status, the anchored passage (path, quote, 32 characters before and after, position) and the
evidence addresses. You may edit it and push:

- Claims are matched by `id`. A new id creates a claim; its passage is looked up by the quote
  in the named file (a quote that is not found skips the claim). A changed quote or path moves
  the claim.
- Kind, cite keys, note and evidence follow the file. Evidence addresses that do not name an
  item of an analysed paper of the project are skipped.
- `status` is ignored: verdicts come only from verification.
- A claim missing from the file is **kept**. To delete one, put its id into `"deleted"`.

## History, versions and restore

**Git & history** in the project rail shows the clone URL, whether changes are not
in git yet, the named versions and the commits with authors and changed files. Click a file for
its diff.

- **Name version** (editors) commits the live state now and tags it `v/<n>` in git, with your
  label.
- **Restore** a single file from a commit, or *Restore all files of this commit* (click twice to
  confirm). A restore is a new change on top: nothing is lost, the history keeps everything.
  Restoring a whole commit also deletes files that did not exist then; generated files and
  `.sqa/claims.json` are not restored. Comments and claims are re-anchored afterwards.
