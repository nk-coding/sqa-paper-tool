# Diagrams

A project can hold two kinds of diagram, each written as a PDF into the project:
**[HyLiMo](https://hylimo.github.io) diagrams**, written as text, and
**[draw.io diagrams](#draw-io-diagrams)**, drawn with the mouse.

## HyLiMo diagrams

HyLiMo draws UML class, sequence, component, activity, use case and deployment diagrams written
as short programs in its language, live as you type. A diagram is a file ending in **`.hyl`**; its PDF is written into the
project, where LaTeX includes it like any figure.

### Creating one

In the file tree, the **New HyLiMo diagram** button (shapes icon, also in the right-click menu)
asks for a name, e.g. `figures/architecture`; `.hyl` is added. The new diagram starts with a small
class diagram and a first line saying where its PDF goes. A `.hyl` file uploaded, pushed with git or
written by an agent is a diagram too.

### Editing: text and picture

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

### The PDF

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

## draw.io diagrams

A file ending in **`.drawio`** opens in [draw.io](https://www.drawio.com/doc/), the diagram editor
for boxes, arrows, flowcharts and architecture sketches. It runs on this server: a diagram never
leaves it.

### Creating one

In the file tree, the **New draw.io diagram** button (also in the right-click menu) asks for a
name, e.g. `figures/overview`; `.drawio` is added. The new diagram starts with one box and the
line saying where its PDF goes. A `.drawio` file uploaded, pushed with git or written by an agent
opens the same way, as long as it is saved uncompressed (draw.io desktop: *File → Properties →
Compressed* off).

### Editing

Draw as in draw.io: shapes from the left, formatting on the right, double-click to type a label,
Ctrl+Z to undo. Every change is saved into the project file at once, and others with the diagram
open see it a moment later. The **Diagram / XML** switch in the bar shows the file as text in the
normal editor, with comments and search; a change there appears in the diagram. If the XML does not
parse, a banner says so and the diagram keeps its last good state.

Viewers and commenters see the diagram but cannot change it. With track changes on, the diagram is
read-only too; change the XML instead, where each change is tracked.

### The PDF

As for HyLiMo: the bar shows where the PDF goes, the first line of the file holds it

```xml
<!-- export: figures/overview.pdf -->
```

and it is written a couple of seconds after you stop changing the diagram, by the **Write the PDF
now** button, and for diagrams nobody has open by a member's browser. The PDF is cropped to the
drawing, in the diagram's light colours whatever theme you use. Labels use Helvetica, Times or Courier (the font
chosen in draw.io decides which); characters outside Western European languages do not show.
