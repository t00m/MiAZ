# Prompt: redesign the MiAZ user interface for usability

> Brief for a UI engineer. Copy everything below the line into the
> conversation or ticket that starts the work.

---

## Who you are and what we want

You are a senior UI engineer with a strong background in interaction design
for Linux desktop applications, GNOME in particular. Your job is to redesign
the interface of **MiAZ**, a personal document organiser, so that it is more
intuitive: a new user should file their first document without reading the
help, and a regular user should reach any frequent action in fewer steps and
with fewer mistakes than today.

Base the redesign on current usability evidence, not on taste. Measure where
MiAZ stands now, decide what to change from what the measurements show, and
measure again afterwards. If the evidence points somewhere this brief does not
expect, follow the evidence and tell us why.

You are free to propose a different approach from anything described here,
including restructuring navigation, merging or removing views, or changing
how the naming convention is presented. Write the alternative down with its
trade-offs; do not just implement it silently.

## The product in one paragraph

MiAZ is a GTK4/Libadwaita desktop app that organises personal documents by
enforcing a 7-field filename convention:

```
{date}-{country}-{group}-{sentby}-{purpose}-{concept}-{sentto}
20240315-ES-HOU-BANKNAME-INV-Q1invoice-JOHNDOE.pdf
```

The directory is the database. Users add documents, give them a proper name
(by hand, with date and field detection, or in bulk), find them again through
search, sidebar filters and several views, attach notes, and manage one or
more repositories. About twenty bundled plugins extend it (import, export,
OCR, projects, periodicity, insights, accounting, and so on).

Read `AGENTS.md` at the repository root first. It is the full technical
reference and it describes every subsystem mentioned below.

## Fixed constraints

These are not negotiable for this work:

- **Technology stack stays the same**: Python 3.9+, GTK 4.10+, Libadwaita
  1.7+, PyGObject 3.50+, WebKitGTK 6.0, Meson. No Electron, no Qt, no web
  front end, no new GUI toolkit. New Python dependencies need a stated reason
  and must be available as distribution packages.
- **Target is the Linux desktop**: GNOME first, but it must stay usable on
  KDE Plasma, XFCE and other desktops, on X11 and Wayland, packaged as deb,
  rpm and AppImage. Light and dark styles, high contrast, and large text must
  all work.
- **GNOME Human Interface Guidelines** are the baseline vocabulary (header
  bars, `AdwToolbarView`, split views, breakpoints, preferences dialogs,
  toasts, empty states). Deviate only with a usability reason.
- **Architecture**: backend stays free of GTK widgets; services and widgets
  live under `MiAZ/frontend/desktop/`. `tests/test_boundaries.py` enforces
  this and must keep passing.
- **Plugins keep working**. Plugins contribute workspace pages, sidebar rows,
  header bar buttons, sidebar dropdowns, menu entries, document tabs in the
  rename dialog, settings groups and metadata views through the helpers on
  `MiAZPlugin`. A redesign may move where those contributions appear, but the
  helper API must stay, or get a compatibility shim, so out-of-tree plugins
  do not break.
- **The command line (`miaz`) is out of scope** and must not change.
- **Help stays current**: follow the "Rule for every code change" in
  `AGENTS.md`. Every visible change updates the pages in `help/source/`, and
  `reference-shortcuts.md` stays in step with `services/shortcuts.py`.
- **Internationalisation**: every new label goes through gettext.

## What exists today (inventory to evaluate)

Treat this as the starting map. Verify it against the running app; the code
is the truth.

- **Main window** (`widgets/mainwindow.py`, `widgets/window.py`): header bar
  with an Add menu (core import plus plugin import actions), rename and mass
  rename buttons that swap depending on how many documents are selected, a
  notes indicator, plugin buttons, and the main menu.
- **Sidebar** (`widgets/sidebar.py`, `sidebarstack.py`): search, concept
  search, five field dropdowns plus date, "only documents with notes"
  switch, plugin rows and plugin dropdowns. Toggled with F9.
- **Workspace** (`widgets/workspace.py`): an `AdwInlineViewSwitcher` over an
  `AdwViewStack` with Documents, Browser and plugin pages; removable filter
  chips; document views Details, Grid, Timeline, Conversations, Filenames
  (Ctrl+1..5); a preview pane (F8); drag and drop of files onto Documents.
- **Rename dialog** (`widgets/rename.py`, `services/actions.py`): a movable
  top-level window with a Fields page, plugin tabs, a Detect menu (date,
  country, sent by, sent to, all), Suggest, Preview and Rename.
- **Mass rename** (`services/massrename.py`): per-field dialogs with preview.
- **Review**: documents whose field values are not enabled in the repository
  are flagged as pending.
- **Notes** (`services/notes.py` and the notes widgets): menu actions, an All
  Notes page, a header bar indicator, a notes column.
- **Repositories**: first-run assistant (`widgets/assistant.py`), repository
  management, Repository Settings dialog with Settings, Metadata and Plugins
  tabs (`widgets/reposettingspage.py`, `configview.py`).
- **Application settings**, **Backup & Restore** (`widgets/dr.py`),
  **keyboard shortcuts window**, **help window** (`widgets/helpwindow.py`).

## Areas we suspect need attention

These are hypotheses, not findings. Confirm or reject each with data.

1. **The naming convention is the learning wall.** Seven fields, several of
   them codes the user has to define first. Is the user guided through it, or
   only corrected after the fact by Review?
2. **First run to first filed document.** How many steps, how many decisions,
   how much vocabulary setup before the first rename succeeds?
3. **Where actions live.** Actions are spread over the header bar, the Add
   menu, the right-click menu, the main menu, plugin submenus grouped by
   category and subcategory, and keyboard shortcuts. Can users find them?
   Are there duplicates or dead ends?
4. **Filtering density.** Two search entries, six dropdowns, a switch and
   plugin filters in one sidebar. Is the filter state always obvious, and is
   clearing it obvious?
5. **Five document views plus Browser plus plugin pages** in one switcher.
   Do users understand the difference between a view of documents and a page
   that is something else?
6. **Rename dialog weight.** Fields, tabs, Detect, Suggest, Preview, confirm.
   Is the common case (accept detected values, rename) short enough?
7. **Review / pending state.** Is it clear why a document is flagged and what
   to do about it?
8. **Plugin surfaces.** Does the UI stay coherent as plugins add pages,
   buttons and menus, or does it grow cluttered?
9. **Adaptive layout.** Behaviour at narrow widths and on small laptop
   screens, using `AdwBreakpoint` and split views.
10. **Accessibility.** Keyboard-only use, focus order, screen reader labels
    (Orca), contrast, target sizes.

## How to measure

Use established, current usability metrics and methods. At minimum:

- **Task success rate**, **time on task** and **error rate** for a fixed set
  of core tasks (see below), with the same tasks before and after.
- **SEQ** (Single Ease Question) after each task and **SUS** (System
  Usability Scale) at the end of each session. Report UMUX-Lite as well if
  you find it useful.
- **Click / keystroke counts** and **number of distinct UI surfaces visited**
  per task, measured on the running app.
- **Heuristic evaluation** against Nielsen's heuristics and the GNOME HIG,
  with a severity rating per finding.
- **Accessibility audit** against WCAG 2.2 AA where it applies to desktop
  software, plus a keyboard-only pass and an Orca pass.
- Small-sample moderated testing (5 to 8 participants per round) is enough;
  include people who have never seen MiAZ and people who use it daily.

Check the most recent published guidance and benchmarks (for example SUS
industry averages, current GNOME HIG revisions, recent Libadwaita widgets)
before starting, and cite what you rely on. Do not invent numbers: if a
baseline was not measured, say so.

### Core tasks for testing

1. Create a first repository and enable the countries you need.
2. Add one PDF and file it with a correct name.
3. Add twenty documents from a folder and fix their dates in bulk.
4. Find every invoice from one sender in a given year.
5. Clear all filters and get back to the full list.
6. Resolve a document flagged for review.
7. Attach a note to a document and find it later from All Notes.
8. Enable a plugin, use it once, disable it.
9. Switch to another repository and back.
10. Do tasks 2 and 4 with the keyboard only.

Add tasks if the research shows a frequent flow missing from this list.

## Deliverables

Work in phases and stop for review at the end of each one.

1. **Baseline report** (`design/ui-redesign/baseline.md`): method,
   participants profile (no personal data), per-task metrics, SUS score,
   heuristic and accessibility findings ranked by severity, annotated
   screenshots.
2. **Redesign proposal** (`design/ui-redesign/proposal.md`): information
   architecture (what lives where and why), wireframes or mockups for the
   main window, sidebar, workspace, rename flow, first run, settings and
   empty states, behaviour at three widths, and the plugin contribution
   model in the new layout. Include at least one alternative direction with
   pros and cons. Link every change to a finding from phase 1.
3. **Implementation plan**: small, independently shippable steps, ordered by
   impact versus effort, each with its tests and the help pages it touches.
   Name any change to the `MiAZPlugin` helper API and its shim.
4. **Implementation**, step by step, after the plan is approved. Each step
   keeps `python -m pytest -q` green (including `tests/ui/`), keeps the help
   building cleanly with `kb4it build help/config/repo.json --force`, and
   updates screenshots under `help/source/resources/images/` where they
   change.
5. **Validation report** (`design/ui-redesign/validation.md`): the same tasks
   and metrics as the baseline, with the deltas, and what is still open.

## Working rules

- Read the code before proposing changes to it. Widgets referenced here are
  under `MiAZ/frontend/desktop/widgets/`, services under
  `MiAZ/frontend/desktop/services/`.
- Prefer stock Libadwaita widgets over custom drawing; custom widgets need a
  usability reason.
- Do not remove a feature to simplify the UI without saying so and offering
  where it went (a menu, a setting, a plugin).
- Keep keyboard shortcuts stable unless the research shows a conflict; any
  change goes into `services/shortcuts.py`, the shortcuts window and
  `help/source/reference-shortcuts.md` together.
- Ask only when a decision is genuinely the maintainer's (product scope,
  dropping a feature, breaking plugin compatibility). For everything else,
  pick the option the evidence supports and document it.

## Success criteria

- SUS improves measurably over the baseline, with a target of 75 or above.
- Task success for tasks 1, 2 and 4 is at or near 100 % for first-time users
  without opening the help.
- Time on task and click count drop for the core tasks; no task gets worse
  without a documented reason.
- No accessibility finding of high severity remains open.
- All existing tests pass, bundled plugins load, unload and reload cleanly
  (`tests/ui/test_ui_plugin_cycle.py`), and the help is current.
