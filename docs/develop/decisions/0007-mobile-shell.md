# ADR 7: A mobile shell for phones

Status: accepted (2026-12-18). The layout was proposed as clickable mockups (a Design canvas, private
to the product owner: https://claude.ai/artifact/XvYj5xBQx74cqchXSqqzvj); the owner answered its open
questions the same day ("Decided by the user"). **All three phases are built** (2026-12-18); how it
works is described in docs/develop/architecture.md, "Mobile shell".

## Context

The app has no mobile mode. On a phone the rails, side panels, top bars and the editor/PDF split do
not fit; hover-only affordances (hover cards, row actions, tooltips) cannot be reached by touch.
Nobody writes LaTeX on a phone, but people do want to, from a phone:

- read the compiled PDF of a manuscript;
- read and write comments, answer suggestions, and be mentioned (ADR 6 brings them to the phone);
- read papers in the literature;
- give tasks to the built-in agent and follow its results;
- check claims.

Tablets and small laptops (768 px and up) keep the desktop shell; its top bars degrade gracefully with
an overflow menu (built separately, before this ADR).

## Decided by the user (2026-12-18)

1. **Below 768 px a project uses a bottom tab bar instead of the rail**: PDF · Review · Literature ·
   Chat · More.
2. **The tabs are icons only**, like the rail (names for screen readers, and shown on long-press).
3. **A project opens on the PDF tab** on a phone.
4. **Verify claims works on phones, verdicts included.** (The area is called *Claims* since 2026-12-20.)
5. **The source editor stays desktop-only**; on a phone, files are read-only.

## Decision

### 1. One app, two shells, same routes

- `useViewport()` (one `matchMedia('(max-width: 767.98px)')`, reactive) decides between the desktop
  shell and the **mobile shell** (`components/mobile/`). Routes, stores, API calls and deep links
  (`?thread=`, `?claim=`, `?item=` …) are the same; only the shell and the panel components differ.
  A link opened on a phone lands on the same thing, shown the mobile way.
- **Top bar** (52 px): back (to the project list, or up one level), title and subtitle (file, build),
  the notification bell (ADR 6), and at most one context action. Nothing else; no overflow of
  desktop controls into it.
- **Bottom tab bar** (inside a project): slim like the reference app Note's bottom navigation, a 48 px
  bar above the safe area with 20 px icons, each tab a 44 px target; the active one marked by a small
  pill behind its icon (its background only, the rail's rule); an unread badge on Review. Hidden only
  while the on-screen keyboard is up: a text field has the focus and the screen has lost a keyboard's
  height (the visual viewport or the window shrank). A tap into a field that brings no keyboard (phone
  emulation in a desktop browser, a hardware keyboard) and a field focused by code keep the bar; the chat
  does not focus its composer on a phone. (Revised 2026-12-18 after the owner tried it: the first bar
  was 56 px with 24 px icons and "huge", the Chat tab hid it, and then tapping the chat's text box
  still did.)
- **More** opens a sheet: Sources, Verify claims (*Claims* since 2026-12-20), Files (read-only), Git & history, Share & members,
  Project settings, Settings, Account.
- **Outside a project** (project list, settings): no tab bar.

### 2. Surfaces

- **Side panels become full screens**; **threads, citations, evidence, menus and dialogs become
  bottom sheets** (one `ui/sheet` component on reka Dialog: drag handle, swipe down to close, focus
  trap, safe-area insets). Settings dialogs open as full-height sheets.
- Touch targets are at least 44 × 44 px; the controls are drawn at their compact desktop size (a
  28 px switch, 28–32 px buttons) and the target reaches past the drawn box (a transparent hit area
  of at least 44 × 44 px centred on the control, index.css), with 44 px bands and spacing so targets
  neither clip nor overlap. (Revised 2026-12-18 after the owner tried it: growing every box to 44 px
  drew switches and buttons "too large"; the reasons are in docs/develop/architecture.md "Mobile
  shell", **Touch**.) Hover-only affordances get a tap equivalent: hover cards
  open on tap (citations, glyphs), row hover actions move into a "…" button on the row (long-press
  opens the same menu, never the only way), tooltips show on long-press.
- The existing design rules hold: tokens, rows with dividers, pills, Lucide icons, no gradients
  except the mark, mpa scroll thumbs (on touch they appear while scrolling only).

### 3. Screens (as in the mockups)

| Screen | What it shows | Notes |
|---|---|---|
| Projects | search, tag filter chips (personal tags), rows with role, date, unread count | row menu: "…" button and long-press |
| PDF (default tab) | latest build, full width, page indicator, find, "comments on/off" | pinch zoom anchored at the fingers; selection menu below the selection: Comment · Claim · Suggest, drafts open in a sheet; faint comment marks, tapping one opens its thread; a chip "N on this page" opens the review list for that page |
| Thread sheet | quoted passage, comments, reply box with @mention autocomplete above it, Resolve | the same component as the review margin's card body |
| Review | list of review items, filter **Comments & suggestions** (default) · Claims · All and "open only" in one slim band | a row opens its thread or suggestion in a sheet; accept/reject on suggestions |
| Literature | paper list → reader with **Text** (default, the extracted structure, reflowed) and **PDF** | evidence items marked; figures open full screen; the Text/PDF switch and "Ask the agent" share one slim bar above the paper |
| Chat | one chat full screen, chats list behind a button, citation chips open the evidence sheet | agent results (suggestions, builds) as cards linking to Review / PDF |
| Verify | claims list → claim screen with passage, evidence and verdict buttons | verdicts as on desktop (decision 4); the manuscript PDF as a tab of the claim screen |
| Files | file tree (folders fold on tap) → a file: text read-only with find and syntax colours, a PDF in the phone's PDF viewer, an image as a picture, anything else as a download | no Monaco editor on phones (its colorizer colours the text); revised 2026-12-18: the first build listed the files flat and showed no binaries, the owner asked for the tree and for PDFs to open |

### 4. What stays desktop-only

Editing source text, the file tree's write actions, Git operations other than history, share-link
and token management beyond viewing, admin pages. They show a short "open on a larger screen" note
where a link leads there.

### 5. Testing

- Playwright projects for a phone viewport (390 × 844, touch, `isMobile`) run the mobile specs:
  open a project → PDF tab; select text → comment draft → saved; mention autocomplete; Review default
  filter; Literature text view; Chat sends a task; Verify sets a verdict.
- A guard spec walks every mobile screen and asserts **no horizontal overflow** and **every
  interactive element at least 44 px**.
- Vitest guards: shell switching at the breakpoint, the tab bar's icon-only rule (aria-labels, no
  text), the sheet component's focus handling.

### 6. Phases

1. Shell, top bar, tab bar, More sheet, `ui/sheet`, PDF tab with selection drafts and thread sheet,
   Review tab.
2. Literature, Chat, Verify (verdicts), Files read-only.
3. Project list, settings as sheets, tap equivalents of hover affordances everywhere, polish and the
   overflow/target-size guard.

## Consequences

- A second set of shell and panel components to keep in step with the desktop ones; panel
  *contents* (thread body, claim body, chat messages, PDF viewer) are shared, so features land in
  both.
- CLAUDE.md's Design section gets a line for the mobile shell (tab bar icons only, sheets).
