# Search and replace

The editor searches in two places: inside the open file, and across every text file of the
project. Both use the same options, and a replacement is an ordinary edit that everyone with
the project open sees at once.

## In the open file

**Ctrl+F** opens the find bar above the editor; **Ctrl+H** (or **Ctrl+Alt+F**) opens it with
the replace field. Matches are highlighted in the text, and the bar shows "3 of 12".

| Keys | Action |
|---|---|
| Ctrl+F | find (a one-line selection becomes the search text) |
| Ctrl+H, Ctrl+Alt+F | find and replace |
| Enter, Shift+Enter (in the search field) | next / previous match |
| F3 or Ctrl+G, Shift+F3 or Ctrl+Shift+G | next / previous match |
| Enter (in the replace field) | replace the current match and go to the next |
| Ctrl+Alt+Enter (in the replace field) | replace all matches in the file |
| Alt+C, Alt+W, Alt+R | match case, whole word, regular expression on/off |
| Escape | close the bar |

On a Mac, Cmd replaces Ctrl. *Select all matches* puts a cursor on every match so you can edit
them together. Files you may only read (as a viewer or commenter, and generated files such as
`sqa-refs.bib`) have the find bar without the replace field.

## Across the project

**Ctrl+Shift+F** anywhere in the project, or **Search & replace** in the project rail, opens the
project search in the side panel. A one-line selection in the editor is taken as the
search text. Results appear while you type, grouped by file with the matched line; the folder
of each file is shown next to its name, and a file can be collapsed. A click on a match opens
the file there with the match selected, and the PDF scrolls to it. The results refresh when files change; *Search again* runs the search anew.

- **Options**: the three toggles in the field — match case, whole word, regular expression.
- **Filters**: *Files to include / exclude* opens two fields with comma-separated patterns,
  for example `*.tex, sections` to include and `*.bib` to exclude. A pattern without a slash
  matches a name in any folder; a folder name includes everything in it. `*` and `?` stand for
  characters within a name, `**` for any number of folders; a pattern has at most 16 wildcards.
- **Limits**: very long result lists stop after the first 2000 matches ("First 2000 results …;
  narrow the search"). A regular expression that takes too long is refused with a message;
  simplify it.

**Replace** (editors): open the replace field with the arrow left of the search field and type
the replacement; each match then shows the old text struck through and the new text next to it.

- The button on a **match** replaces just that one.
- The button on a **file** replaces every match in that file, after a confirmation with the
  count.
- *Replace all* next to the replace field replaces every listed match in every file, after a
  confirmation ("Replace 14 matches in 3 files with …?"). It is not offered while the results
  are cut off at the limit.

Generated files such as `sqa-refs.bib` appear in the results marked *read-only* and are never
changed by a replace. If a file changed between the search and the replace (someone kept
typing), nothing is replaced: the results refresh, check them and try again. Comments and
claims on text that the replace does not touch stay where they are.

In regular-expression mode the replacement may use `$&` (the whole match), `$1`, `$2`, …
(groups), `$$` (a dollar sign) and `\n`, `\t`. Regular expressions match line by line (`^` and
`$` mark line starts and ends).

Share-link guests search `sqa-refs.bib` without the entries of confidential papers, agent tokens
without those of confidential papers that have no confirmed DOI or arXiv id
([Sharing](./writing-sharing#guests-and-tokens-are-external)).

The search panel's layout follows the workbench search panel of
[mdeo-cloud](https://github.com/mde-optimiser/mdeo-cloud) (EPL-2.0) and VS Code; it was written
anew, no code was copied.
