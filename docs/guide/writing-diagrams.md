# Diagrams

A project can hold **[HyLiMo](https://hylimo.github.io) diagrams**: UML class, sequence,
component, activity, use case and deployment diagrams written as short programs in HyLiMo's
language and drawn live. A diagram is a file ending in **`.hyl`**; its PDF is written into the
project, where LaTeX includes it like any figure.

## Creating one

In the file tree, the **New HyLiMo diagram** button (shapes icon, also in the right-click menu)
asks for a name, e.g. `figures/architecture`; `.hyl` is added. The new diagram starts with a small
class diagram and a first line saying where its PDF goes. A `.hyl` file uploaded, pushed with git or
written by an agent is a diagram too.

## Editing: text and picture

A diagram opens split in two (drag the bar between them to resize):

- **Left, the source**, in the normal editor: others' cursors, comments, completion
  (Ctrl+Space) and errors underlined as you type.
- **Right, the diagram**, redrawn as you type. Drag an element, resize it, bend a connection: the
  change is written back into the source (a `layout { pos = … }` block, for instance), so it is an
  ordinary edit: everybody sees it, and Ctrl+Z takes it back. The toolbox at the top right adds new
  elements; the mouse wheel zooms, dragging the background pans.

Viewers and commenters see both halves and can pan and zoom, but not change anything.

HyLiMo's website, [hylimo.github.io](https://hylimo.github.io), documents the language and every
diagram type, with examples.

## The PDF

The bar above the diagram shows where the PDF goes, e.g. `figures/architecture.pdf`, a path in the
project. Change it there (Enter to confirm) or in the first line of the source:

```
// export: figures/architecture.pdf
```

Without that line the PDF goes beside the diagram with the same name; `// export: none` writes no
PDF. The PDF is always black on white, whatever theme you use.

It is written

- a couple of seconds after you stop changing the diagram,
- when you click the **Write the PDF now** button in the bar,
- and, for diagrams nobody has open (changed by an agent or a git push, say), by the browser of a
  member who may edit and has the project open, before a compile started there too.

The bar says when the PDF was last written, or why not (the diagram has errors, the path is not a
`.pdf` path). Include it in LaTeX like any figure:

```latex
\begin{figure}
  \centering
  \includegraphics[width=\linewidth]{figures/architecture.pdf}
  \caption{Architecture}
\end{figure}
```

If you change the target, the old PDF stays; delete it in the file tree.
