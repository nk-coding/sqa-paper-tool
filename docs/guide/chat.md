# Chat and reports

The **Chat** rail item of a project opens the research chat over the project's
literature. Without an open chat it shows the message field right away; the first message
starts a new chat and opens it (*New chat* in the header goes back to that field). The pill under
the field sets the chat's scope: **all papers** of the project (the default) or a few **picked
papers**; the agent only reads papers in its scope (confidential ones included — the chat runs in
the house).

The workbench has three columns:

- **Sources | Chats | Reports** — the cited places of the open chat grouped per paper, the
  project's chats (private to you), and the project's reports.
- **Chat** — ask; `#` names a paper of the scope. The agent searches, reads sections, looks
  at figures and tables and answers with numbered citations `[n]`. A check afterwards marks
  every citing sentence as supported, partly supported or not supported.
- **Reader** — a citation or a source row opens the cited paper at the cited sentence or
  figure. Its title opens the full reader under [Literature](./related-work).

## Reports

*Save the last answer as a report* (or let the agent write one) turns an answer into a
report: Markdown whose `[Source n]` markers stay linked to the cited places. The author
edits it, shares it with the project and deletes it; everyone who can read it exports it as
Markdown, BibTeX (the cited papers) or LaTeX (`.tex` with `\cite` keys plus `.bib`).
Reports open from the *Reports* tab of the chat; Ctrl+F (⌘F) in an open report finds in its text.

See [Verifying citations](./verifying-citations) for how the check works.
