# MiAZ UI redesign: phase 3 implementation plan

Date: 2026-12-20. Implements [`proposal.md`](proposal.md). Each step is
small enough to ship on its own, keeps `python -m pytest -q` and the UI tests
(`scripts/checks/run_ui_tests.sh`) green, and updates the help in the same
commit, as `AGENTS.md` requires. Ordered by impact on the targets against
effort: the first five steps carry the severity 3 and 4 findings.

Legend: **Impact** H/M/L on the brief's targets; **Effort** S (< 1 h),
M (a few hours), L (a day or more).

| # | Step | Findings | Impact | Effort | Main files | Tests | Help pages |
|---|---|---|---|---|---|---|---|
| 1 | **Filters mean what they say.** Clear filters (button, Esc, empty page) and startup select "All documents". The sidebar counter speaks in words. The empty page offers "Clear filters" when a filter is active. Sidebar gear tooltip says "Repository settings"; clear-filters gets its own icon | F-01, F-02, F-13, F-16 | H | S | `widgets/workspace.py`, `widgets/mainwindow.py`, `widgets/sidebar.py`, `widgets/pages.py` | update `test_ui_repository.py`, `test_ui_sidebar.py`; new `test_ui_redesign.py::test_clear_filters_shows_every_document`, `…::test_startup_shows_every_document`, `…::test_empty_page_offers_clear_filters` | `howto-search-filter.md`, `reference-views.md` |
| 2 | **Year filter.** One Date entry per calendar year with documents. `resolve_preset` learns `year-YYYY`; `set_query` writes it back | F-07 | H | S | `backend/query.py`, `widgets/workspace.py` | `tests/test_query.py` new cases; UI: the Date list holds the repository's years | `howto-search-filter.md` |
| 3 | **A new document stays in front of you.** One added document → rename window opens on it; several → workspace shows them ("Just added"), selected. Toast wording with plural forms | F-03, F-20 | H | M | `services/importdoc.py` | `test_ui_import.py`: one file opens rename, many show the list | `howto-add-documents.md`, `getting-started.md` |
| 4 | **Narrow windows keep every page.** `AdwViewSwitcherBar` at the bottom, revealed by the existing 720 sp breakpoint | F-04 | H | S | `widgets/mainwindow.py` | UI: at 360 px the bar is revealed and lists every visible page | `reference-views.md` |
| 5 | **Mass rename keeps good dates.** Detection failure keeps a valid current date; summary counts read / kept / unknown | F-05 | H | S | `services/massrename.py` | unit test for the per-item choice | `howto-mass-rename.md` |
| 6 | **Shorter rename.** "Fill from document" button (Detect every field). Rename applies without "Are you sure?"; the toast carries Undo | F-15, task 2 | H | M | `services/actions.py` | `test_ui_rename.py`: rename applies on one response; Undo restores | `howto-rename-document.md` |
| 7 | **Add is one click.** `AdwSplitButton`: main part adds files, arrow keeps the menu | task 2 | M | S | `widgets/mainwindow.py` | `test_ui_import.py`: the button is a split button whose menu holds both core entries and Import plugins | `howto-add-documents.md` |
| 8 | **Repository button.** Header bar start: current repository; menu switches, opens settings and management | F-11, F-02 | H | M | `widgets/mainwindow.py` | UI: the menu lists every repository; picking one switches | `howto-repositories.md` |
| 9 | **Labelled selection verbs.** Open / Rename / Rename… with labels when wide, icons when narrow | F-06 | M | S | `widgets/mainwindow.py` | UI: buttons carry labels when wide and none when narrow | `howto-rename-document.md`, `howto-mass-rename.md` |
| 10 | **Flatter selection menu.** Notes as a section; plugin entries one submenu per subcategory; repository item removed | F-08 | M | M | `app.py`, `widgets/mainwindow.py` | rewrite `test_ui_plugin_menus.py` around the new shape; cycle tests unchanged | `howto-notes.md`, `dev-plugins.md` |
| 11 | **First run counts right and needs a country.** | F-09, F-10 | M | S | `widgets/assistant.py` | UI: step counter total is constant; Next off with no country | `getting-started.md` |
| 12 | **Review says why; contrast and targets.** Warning icon + tooltip on unknown values; darker red; column header and intro contrast ≥ 4.5:1; chips ≥ 24 px; chips row not its own Tab stop; plain Cancel buttons | F-12, F-18 (part), F-19, contrast, SC 2.5.8 | M | M | `widgets/columnview.py`, `widgets/chip.py`, `widgets/workspace.py`, CSS | UI: unknown cells have a tooltip; chip height ≥ 24 | `howto-review-documents.md` |
| 13 | **Validation tooling.** Extend `tools/drive*.py` to measure the target paths and checks after the change | all | — | S | `design/ui-redesign/tools/` | n/a | n/a |

Deferred, with reasons in the proposal (section 7): F-14 sidebar reordering,
F-17 two-list vocabulary editor, F-18 dialog layout unification.

## Plugin API

No `MiAZPlugin` helper is added, renamed or removed, so no shim is
needed. One observable change for out-of-tree plugins, recorded in
`dev-plugins.md` and the changelog: `app.install_plugin_menu(category,
subcategory)` still returns the subcategory `Gio.Menu`, but the selection
menu now shows the subcategory submenu directly instead of nesting it under
a category submenu. A plugin that appended items to the returned menu keeps
working; one that looked up the category submenu by its widget key and
appended to it directly finds a menu that is no longer shown.

## Keyboard shortcuts

Unchanged. No key is added, moved or removed, so `services/shortcuts.py`,
the shortcuts window and `reference-shortcuts.md` stay as they are.

## How each step is checked

1. `python -m pytest -q` (unit tests).
2. `scripts/checks/run_ui_tests.sh` with the files the step touches, and
   the full UI suite before the last commit.
3. `kb4it build help/config/repo.json --force` with no warnings, and
   `python -m pytest -q tests/test_help.py`.

These run in the Ubuntu 26.04 container from `tools/Dockerfile`, since the
host's Libadwaita is older than the 1.7 MiAZ needs.
