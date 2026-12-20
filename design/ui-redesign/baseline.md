# MiAZ UI redesign: phase 1 baseline

Date: 2026-12-20. Build: branch `claude/beautiful-gauss-up9fmk`, MiAZ 0.5.0
from source. Brief: [`design/prompts/ui-redesign.md`](../prompts/ui-redesign.md).

This is where the interface stands before any change. It is the reference
the validation report (phase 5) will measure against. Read section 1 before
the numbers: some metrics in the brief cannot be produced without
participants, and they are marked **not measured** rather than estimated.

## 1. Method

### What was done

- **Running the real application.** MiAZ was started from source inside an
  Ubuntu 26.04 container (GTK 4.22, Libadwaita 1.9, PyGObject 3.56) on Xvfb
  with a session D-Bus and the AT-SPI bus. A script seeded a realistic
  repository and drove the window in process, the same way
  `tests/ui/conftest.py` does. Everything needed to reproduce it is in
  [`tools/`](tools/) (see section 7).
- **Seeded data.** Repository "Family": 62 documents dated 2024 to 2026,
  3 countries, 5 groups, 5 purposes, 8 senders, 3 recipients; 2 documents
  carry values the repository does not know (an unknown sender, a country
  not enabled), so they land in Review. A second, empty repository "Work"
  exists for switching. Plugins enabled: Project management, Periodicity.
  A `Downloads` folder holds 20 PDFs for the import tasks. A separate run
  started with no repository at all, for the first-run assistant.
- **Screenshots** at four window widths (1270, 1014, 790 and 550 px) and of
  every main surface: [`baseline-img/`](baseline-img/).
- **Shortest-path counts.** Each core task was walked on the build, or
  traced through the code where driving it was not practical, counting pointer
  actions (click, selection), text inputs and distinct UI surfaces. Each
  count says which of the two it is.
- **Heuristic evaluation** against Nielsen's ten heuristics and the GNOME
  HIG, severity on Nielsen's 0 to 4 scale (0 not a problem, 1 cosmetic,
  2 minor, 3 major, 4 catastrophe). One evaluator; see limits.
- **Accessibility checks.** AT-SPI tree dump of the main window and of a
  dialog (every showing node, its role and accessible name), a Tab-order
  probe, colour contrast sampled from the screenshots (WCAG 2.2 SC 1.4.3),
  target sizes from widget allocations (SC 2.5.8), use of colour alone
  (SC 1.4.1).
- **Code reading** to confirm every finding that looked like a bug or a
  design decision, so the proposal can tell the two apart.

### What was not done, and why

| Metric from the brief | Status |
|---|---|
| Task success rate | **Not measured.** Needs participants. |
| Time on task | **Not measured.** Needs participants; machine timings of a script are not time on task. |
| Error rate | **Not measured.** Needs participants. |
| SEQ per task | **Not measured.** Needs participants. |
| SUS / UMUX-Lite | **Not measured.** Needs participants. |
| Click / keystroke counts | Measured as shortest expert path (section 3). Real users take longer paths; these are a floor, not an average. |
| Heuristic evaluation | Done, one evaluator (section 4). |
| Accessibility audit | Partly done (section 5). Not done: a real Orca session, high-contrast theme, large-text setting, a keyboard pass with a window manager. |

**Participants: none.** No moderated sessions were run, so there is no
participant profile to report. The participant metrics stay empty until a
round of 5 to 8 sessions is run with the tasks in section 3. When that
happens, the SUS result should be read against the published average of 68
(Sauro, *A Practical Guide to the System Usability Scale*, 2011; see
section 8), and nothing in this report should be used as a substitute.

### Limits of this baseline

- One evaluator, who also read the code. Heuristic evaluation by one person
  finds roughly a third of the problems a group of three to five finds
  (Nielsen and Landauer, 1993). Treat section 4 as a floor.
- Xvfb has no window manager. Window placement, focus routing and the
  GSettings schema (not installed in the container, so default window
  geometry was used) can differ from a desktop session. Findings that depend
  on this are marked **needs confirmation**.
- Fonts: the container has Cantarell and DejaVu; the list cells render in a
  monospace face, which matches what the help screenshots show.
- Contrast ratios were sampled from anti-aliased text in PNGs, taking the
  darkest pixel of the glyphs. That over-estimates contrast slightly, so a
  value reported as failing fails at least by that much.

## 2. Inventory: what the window offers today

Counted on the running build, repository "Family", nothing selected.

| Surface | Contents |
|---|---|
| Header bar | Sidebar toggle; page switcher Documents / Browser / Notes; main menu (Settings, Keyboard Shortcuts, Help, About, Quit) |
| Workspace toolbar | 5 view toggles (Details, Grid, Timeline, Conversations, Filenames) with icons only; Review toggle with count; Add menu; preview toggle; "⋮" actions menu. With a selection: view, rename (1 selected) or mass rename (2+), delete |
| Filter chips row | One chip per active filter |
| Sidebar (hidden on start) | Repository settings button, clear-filters button, search, Date preset, 5 field dropdowns, concept search, "Only with notes" switch, plugin dropdowns (2 here), repository name and a `selected / in view / total` counter |
| Selection menu ("⋮" / right click) | 19 items. "Repository Family" (opens Repository settings); Documents › Annotation › Notes › 4 items; Documents › Periodicity › 3; Documents › Projects › 3; Mass renaming › 7; Copy document names |
| Add menu | 2 items: Add new document(s), Add documents from a directory |
| Keyboard | 26 application accelerators (full list: `help/source/reference-shortcuts.md`) |
| Rename window | 7 field rows, each with a dropdown, a "+" (add value) and a per-field action; filename preview old/new; Fields tab menu, Suggest menu; Cancel, Preview, Rename |
| Repository settings | Tabs Metadata (Countries, Groups, Purposes, Senders, Recipients, plugin vocabularies), Plugins, Settings. Each vocabulary is a two-list "available / enabled" transfer with › ‹ buttons |
| Application settings | Preferences (active repository, sidebar toggle button, external libraries), Backup & Restore |

## 3. Core tasks: shortest path on the build

Columns: **A** pointer actions, **T** text inputs, **S** distinct surfaces
(windows, dialogs, menus, panes) the user has to visit. **How** says
whether the count was driven on the build or traced from code and
screenshots. Participant metrics are left empty on purpose.

| # | Task | A | T | S | How | Success / time / errors / SEQ | Main obstacles (finding ids) |
|---|---|---|---|---|---|---|---|
| 1 | Create a first repository and enable 3 countries | 10 | 4 | 4 | Driven | Not measured | Step counter changes from "of 2" to "of 4" and a "Finish" button that does not finish (F-09); 0 countries accepted, then a settings window opens unexplained (F-10); one country at a time through a transfer list (F-17) |
| 2 | Add one PDF and file it with a correct name | ~19 | 1 | 7 | Traced | Not measured | Imported document disappears into Review, the toast does not say so or offer Rename (F-03); 5 dropdowns of 2 actions each in the rename window; Detect lives in a menu (F-15) |
| 3 | Add 20 documents from a folder, fix their dates in bulk | ~10 | 0 | 6 | Traced | Not measured | Same Review hand-off (F-03); "Detect date from each file" is on by default and replaces good dates with 99991231 (F-05) |
| 4 | Find every invoice from one sender in 2025 | 6 | 0 to 1 | 2 | Driven | Not measured | Sidebar hidden at start (F-02); Date offers only relative presets, no calendar year (F-07); free-text search for "2025" is the workaround |
| 5 | Clear all filters and get back to the full list | 3 | 0 | 2 | Driven | Not measured | "Clear all filters" shows 1 of 62 documents (F-01); Review documents stay hidden |
| 6 | Resolve a document flagged for review | 7 to 9 | 0 to 2 | 3 | Traced | Not measured | Why it is flagged is red text only (F-12); fixing it may mean adding a vocabulary value from inside the rename window |
| 7 | Attach a note, find it from All Notes | 8 | 2 | 4 | Traced | Not measured | Note actions sit three submenus deep (F-08); Ctrl+N works but nothing on screen shows it |
| 8 | Enable a plugin, use it once, disable it | ~8 | 0 | 4 | Traced | Not measured | Plugins live in Repository settings, behind a sidebar gear labelled "Repository management" (F-13); not screenshotted, count estimated |
| 9 | Switch to another repository and back | 8 | 0 | 6 | Traced | Not measured | Switching is in Application settings › Preferences, not in Repository management (F-11) |
| 10 | Tasks 2 and 4 with the keyboard only | n/a | | | Partly driven | Not measured | Review has no shortcut; Tab order probe got stuck in the filter-chip row (F-19, needs confirmation) |

The rename itself (inside task 2) costs at least 13 actions for a document
whose fields are all new: 5 dropdowns × 2, concept typing, Rename, confirm.

## 4. Heuristic findings

Ranked by severity, then by how many core tasks they touch. "Evidence"
points to a screenshot in `baseline-img/` and, where the behaviour is a
decision in the code, to the file.

| Id | Sev | Heuristic | Finding | Evidence |
|---|---|---|---|---|
| F-01 | 4 | Match with real world; user control | **"Clear all filters" does not show all documents.** It resets every control and then moves the Date preset to the narrowest window that has a document. With this repository that is "Since past month": 1 of 62 shown. Esc and the sidebar clear button both go through this path (whether the Date chip's "×" does too was not checked). A user who wants "everything" has to know to open the Date dropdown. | 01, 06; `workspace.py` `clear_filters` → `_auto_select_date_preset` |
| F-02 | 3 | Visibility of system status | **On start the window shows 1 of 62 documents and the filters that explain it are hidden.** The sidebar is closed by default; only a "Date: Since past month" chip hints at it. The counter `0 / 1 / 62` that would tell the story is inside the hidden sidebar and has no labels. | 01, 04 |
| F-03 | 3 | Visibility; error prevention | **A newly added document vanishes.** Import normalises the name to 7 empty fields except Concept, so the document is pending and hidden from the main list. The toast says "1 documents imported successfully" and offers no next step. The user has to know to press Review, find the file and rename it. This is the main path of the product. | `importdoc.py` `_report`; `util.filename_normalize` |
| F-04 | 3 | Flexibility; consistency (HIG adaptive) | **Below 720 sp the page switcher disappears with no replacement.** Browser and Notes become unreachable by pointer. The Review button shrinks to a bare "2". Columns truncate to "14… 26". HIG and Libadwaita expect an `AdwViewSwitcherBar` at the bottom when the header switcher goes. | 02, 03; `mainwindow.py` `_on_narrow_changed` |
| F-05 | 3 | Error prevention | **Mass rename › Date replaces correct dates with 99991231.** "Detect date from each file" is ticked by default, and a file without a readable date gets `UNKNOWN_DATE` even when its current name has a valid date. The preview shows it and a line says "the rest set to 99991231", but Apply is the default, highlighted button. | 08; `massrename.py` `date_for` |
| F-06 | 3 | Recognition over recall | **The selection actions are icon-only and change with the count.** With one document: view, rename, delete; with two or more, rename becomes a mass-rename menu. Three unlabeled icons plus "⋮" carry the main verbs of the app. | 06 |
| F-07 | 3 | Match with real world | **Dates can only be filtered by relative windows** ("Last 12 months", "2 years", ...). "Everything from 2025" or "Q1 2024" cannot be expressed; `DocumentQuery` already has a date range the UI does not expose. | sidebar Date list; `backend/query.py` |
| F-08 | 2 | Flexibility; aesthetic and minimalist | **The selection menu is organised by plugin taxonomy, not by task.** Create a note is Documents › Annotation › Notes › Create a new note, three levels down. The first item, "Repository Family", reads like a title but opens Repository settings. Mass renaming is a submenu of 7 in the same menu that also has a header button for it. | menu dump, section 2 |
| F-09 | 2 | Visibility; consistency | **The first-run assistant miscounts its own steps.** It starts "Step 1 of 2", shows "Finish" on step 2, then continues to "Step 3 of 4" and "Finish" again. The welcome page is titled "Welcome to AZ Organizer" while the app is MiAZ everywhere else. | 13, 14, 15; `assistant.py` `_update_nav` |
| F-10 | 2 | Error prevention | **The assistant accepts zero countries**, then on finish the main window opens Repository settings with no explanation, because a vocabulary is empty. The user has just finished a wizard and is put into a two-list editor. | 15, 16; `workflow.py` `_check_repo_config` |
| F-11 | 2 | Match with real world | **Switching repository is not where repositories are.** Repository management (Ctrl+R) lists repositories in a transfer list with no "Open"; switching is the "Active repository" row in Application settings. | 10, 11 |
| F-12 | 2 | Help users recognise and recover | **Review explains a problem with colour only.** The unknown value is red text in the row; there is no message saying which field is wrong or what to do (choose another value, or add this one to the repository). | 04 |
| F-13 | 2 | Consistency | **Labels and icons disagree.** The sidebar gear's tooltip says "Repository management" but it opens Repository settings. Clear-filters uses the same icon as a search entry's clear button. Two different things are called "Settings" (application and the repository's Settings tab). | 05, 09; `sidebar.py` |
| F-14 | 2 | Aesthetic and minimalist | **The sidebar stacks 11 controls of equal weight** (2 searches, 6 dropdowns, a switch, plugin dropdowns) with no grouping or order of use. Concept search sits below the dropdowns, far from the main search it overlaps with. | 04 |
| F-15 | 2 | Efficiency | **Detection in the rename window is buried.** Detect date/country/sender/recipient/all exist but sit in a menu; the common case "accept what was detected, then Rename" is not the default path. | 07 |
| F-16 | 2 | Visibility | **Empty state says "reset filters" but has no button for it.** It offers "Add documents" and "Review (2)" only. | 05 |
| F-17 | 2 | Efficiency | **Vocabularies are edited with a two-list transfer.** Enabling a country is filter, select, "›". It is slow for many values, hard with a keyboard, and the two lists look identical apart from a column header in light grey. Same pattern in Repository management. | 09, 10 |
| F-18 | 1 | Aesthetic | **Two visual languages in dialogs.** Application settings is a modern `AdwPreferencesDialog`; Repository management has a full-width green "Close" button; mass rename has full-width red "Cancel" and orange "Apply". Destructive red is used for a plain Cancel. | 08, 10, 11 |
| F-19 | 2 | Accessibility (keyboard) | **Tab order may trap in the filter-chip row.** From the list, 40 Tab presses visited the sidebar toggle, two toggles, then stayed on a `FlowBoxChild` for the remaining 37. **Needs confirmation** on a desktop with a window manager. | `tools/drive2.py` focus probe |
| F-20 | 1 | Consistency | **Wording.** "1 documents imported successfully" (plural with 1); "Add a new countries to this repository" tooltip; "Add new document(s)". | `importdoc.py`, rename tooltips |

Things that work well and should survive the redesign:

- The filter chips row: every active filter is visible and removable in one
  click (apart from F-01's date fallback).
- The empty state pattern itself (icon, title, explanation, actions).
- Rename shows the old and the new filename before anything is written.
- Application settings already follows the HIG preferences layout.
- AT-SPI names: buttons, toggles and dropdowns all expose a name (section 5).
- 26 documented shortcuts, listed in the shortcuts window and the help.

## 5. Accessibility

| Check | Result | Severity |
|---|---|---|
| Accessible names (AT-SPI, main window: 416 showing nodes) | Every button, toggle button, page tab and dropdown has a name. Only 6 unnamed nodes, all table cells: the empty Notes cell and the type/flag image cells of each row. | 1 |
| Accessible names (mass rename dialog: 500 nodes) | One unnamed text entry and one unnamed toggle button, most likely the date entry and its calendar button. | 2 |
| Text contrast, SC 1.4.3 (4.5:1 for normal text) | Column headers in the document list and in the vocabulary lists: **2.2:1, fails.** Red "unknown value" text in Review: **3.6:1, fails** (bold, but below the large-text size). Grey intro paragraph on the assistant welcome page: **3.2:1, fails.** Row text 12.6:1 and empty-state text 12.2:1 pass. | 3 |
| Use of colour, SC 1.4.1 | Review marks unknown values only in red. The rename window shows current and new filename in red and green with no other difference marker. | 3 |
| Target size, SC 2.5.8 (24×24 CSS px minimum) | Filter chips are 20 px high and their "×" is smaller. Other controls measured 34 px or more. | 2 |
| Keyboard | Main actions have shortcuts (26). Review has none. Tab-order trap suspected (F-19). | 2 |
| Narrow widths / zoom | At 550 px the page switcher is gone (F-04); content truncates without a reflow option. | 3 |
| Not checked | A real Orca session, the high-contrast style, large text, keyboard with a window manager. These should be part of the first participant round. | n/a |

## 6. What to measure in the participant round

So that phase 5 has something to compare against, the first round should
record, per task in section 3: success (yes / with help / no), time from
the moment the task is read to the moment the participant says done,
errors (wrong path entered and backed out of), and SEQ. SUS at the end. Add
these to this file as a new section, and do not overwrite sections 3 to 5.

## 7. Reproducing this baseline

Everything ran from the repository checkout, read-only.

```bash
# Libadwaita 1.7+ is not in Ubuntu 24.04, so build a 26.04 image once
docker build -t miaz-ux design/ui-redesign/tools

# Seeded repository: main window, views, review, rename, settings
docker run --rm -v "$PWD":/src:ro -v "$PWD/design/ui-redesign/tools":/work \
    miaz-ux /work/run.sh normal
# Menus, mass rename, notes, repositories, AT-SPI dump, Tab-order probe
docker run --rm -e SCRIPT=drive2.py -v "$PWD":/src:ro \
    -v "$PWD/design/ui-redesign/tools":/work miaz-ux /work/run.sh pass2
# First run, no repository
docker run --rm -e SCRIPT=drive2.py -v "$PWD":/src:ro \
    -v "$PWD/design/ui-redesign/tools":/work miaz-ux /work/run.sh firstrun firstrun
```

Output lands in `tools/out/<run>/` (screenshots, `report.json`,
`atspi-*.json`, `focus-chain.txt`). `crop.sh` produced `baseline-img/`. A
docker daemon must be running (`dockerd` in a container without one).

## 8. Sources

- Sauro, J. (2011). *A Practical Guide to the System Usability Scale.*
  Average SUS across 500 studies: 68. Bangor, Kortum and Miller (2009)
  for the adjective scale (around 71 "good", 85 "excellent"). Useful if a
  participant round is run; SUS is not a target of the brief.
- Sauro, J. and Dumas, J. (2009). Comparison of three one-question,
  post-task usability questionnaires (SEQ).
- Lewis, J., Utesch, B. and Maher, D. (2013). UMUX-LITE.
- Nielsen, J. (1994). Ten usability heuristics; severity ratings for
  usability problems (0 to 4).
- Nielsen, J. and Landauer, T. (1993). A mathematical model of the finding
  of usability problems.
- W3C. Web Content Accessibility Guidelines 2.2 (2023), applied to desktop
  software as WCAG2ICT describes: SC 1.4.1, 1.4.3, 2.5.8.
- GNOME Human Interface Guidelines, developer.gnome.org/hig: adaptive
  layouts, header bars, view switchers, empty states.
- Libadwaita 1.9 API reference: `AdwBreakpoint`, `AdwViewSwitcherBar`,
  `AdwInlineViewSwitcher`, `AdwOverlaySplitView`, `AdwPreferencesDialog`.

These are well-established references. The GNOME and W3C sites are not on
this session's network allowlist, so their current online revisions were
not re-read for this report. The engineer running phase 2 should check them for
changes since.
