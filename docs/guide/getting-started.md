# Getting started

## Finding your way

Everything happens in a **project**: its literature (the papers), an optional LaTeX manuscript,
chats, reports, claims, comments and agent tokens. Outside a project there are only the project
list, your settings and (for administrators) the user administration.

The app shows no product name, only its mark (a teal-to-blue square with LaTeX braces around a
point) at the top of the **side rail** on the left; a click on it opens the project list.
Outside a project the rail holds **Projects** and **Users** (administrators only); at its foot
the **settings** gear and your account.

Inside a project the rail becomes the project's **activity bar**, like in VS Code:

| Icon | Opens |
|---|---|
| **Files** | the file tree and the outline beside the editor |
| **Search & replace** | the project-wide search beside the editor (also Ctrl+Shift+F) |
| **Review** | comments, claims and suggestions as a list beside the editor and the PDF; its badge counts what waits |
| **Literature** | the project's papers: add, search, read, keys and claims |
| **Chat** | the project chat and its reports |
| **Git & history** | clone URL, named versions, commits with diffs and restore |
| **Share & members** | members and their roles, share links, git clone for members |
| **Sources** | code, notes, data and web links as evidence for claims; mostly filled by agents |

Files, Search, Review, Git & history and Share & members open a **side panel** next to the editor;
clicking the highlighted icon again hides or shows the panel. Literature and Chat fill the
main area. At the bottom of the rail are the **project settings** (title, copy, engine, main
file, auto-compile, spell check, agent tokens, archive and delete), the global **settings** and
your account; the mark at the top leads back to the projects.

Both settings open as a **dialog** over the page you are on, with their sections on the left.
The global **settings** hold *Account* (user name, display name, password), *Appearance* (light or
dark theme, language Deutsch/English), *Git access* (set up git on a computer, your git logins), *Agent tokens* (all your tokens, read-only; a click on a
token's project opens that project's settings at its tokens) and *About* (the version that is running and
the open-source software it is made of, each part with its license). An open dialog is part of the
address (`?settings=appearance`, `?projectSettings=tokens`), so it can be bookmarked or sent;
the old addresses `/settings` and `/p/<id>/settings` open the dialogs.

The rail has icons only: hover over an icon or focus it with the keyboard to see its name. The
current one is highlighted, and the browser tab is titled after it. A project without a manuscript
("Literature only") has no Files, Search or Git & history.

## First steps

1. Sign in with **Sign in with SQA** (your institute account; see [Signing in](./sign-in)). On
   a development install without Keycloak, use the local account an administrator created.
2. Pick theme and language under **Settings → Appearance** (local accounts change their password
   under **Settings → Account**).
3. Create a project with **New project**: pick a LaTeX template, or *Literature only* to
   collect and analyse papers without writing (a manuscript can be added later in the project
   settings).
4. Open **Literature** and add papers by DOI, arXiv id or title, from a BibTeX file, or drop
   PDFs. The tool fetches the metadata and analyses the PDF; the state goes from *processing*
   to *ready*. A paper that was already analysed for another project is offered for reuse.
5. Open a paper. The reader shows the PDF; the panel beside it lists outline, figures, tables,
   equations and references. Click an entry to jump to it and highlight it.
6. To let an agent work with the project, create a token in the **project settings → Agent
   tokens**; it sees only this project ([Agent tokens and MCP](./agent-tokens)).
