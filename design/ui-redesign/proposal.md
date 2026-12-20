# MiAZ UI redesign: phase 2 proposal

Date: 2026-12-20. Input: [`baseline.md`](baseline.md) (finding ids F-01 to
F-20) and the targets in the brief
([`design/prompts/ui-redesign.md`](../prompts/ui-redesign.md), "Success
criteria"). Stack unchanged: GTK 4, Libadwaita, PyGObject, WebKitGTK.

## 1. Direction

The baseline says the same thing in several ways: **MiAZ hides state and
moves documents out of sight without saying so.** It starts on 1 of 62
documents with the filters closed (F-02), "clear all filters" is not all
(F-01), a newly added document goes straight to a hidden list (F-03), and
narrow windows drop whole pages (F-04). The verbs are there; the user just
cannot see where things went.

So this is a **repair of the existing layout, not a new one**. The window
keeps its shape (header bar, optional sidebar, document toolbar, views,
bottom-sheet preview), which existing users already know and the help
already documents. The changes fall under four principles:

1. **What you see is what is there.** Filters, counts and repositories are
   visible and say what they do; "clear" clears; a new document stays in
   front of the user.
2. **The main path is short.** Add → name → done, without a menu, a
   confirmation or a hunt through Review.
3. **Verbs are words.** The actions on a selection carry labels when there
   is room; menus are one level deep.
4. **Every width works.** Every page is reachable at 360 px, and nothing is
   shown by colour alone.

Section 6 describes the alternative that was considered and why it is not
the recommendation.

## 2. Information architecture

What lives where after the change, and the finding behind each move.

| Thing | Today | Proposed | Why |
|---|---|---|---|
| Active repository | Window subtitle (not interactive); switching in Application settings | A **repository button at the start of the header bar** (folder icon + name, icon only when narrow). Its menu lists the repositories (pick one to switch), then "Repository settings…" and "Manage repositories…" | F-11, task 9; F-02 (shows which repository is on screen) |
| Sidebar gear | Tooltip "Repository management", opens Repository settings | Tooltip "Repository settings" (it stays: it is what people already click) | F-13 |
| Clear filters | Resets controls, then narrows Date to the nearest non-empty preset | Resets every control, **Date to "All documents"**. Same for Esc and the empty page | F-01, task 5 |
| Date at start | "This month" narrowed to nearest non-empty preset | **"All documents"**, newest first (the list is sorted by date) | F-02 |
| Date filter | 10 relative presets + All | Same presets, then **one entry per calendar year that has documents** ("2026", "2025", …), then All | F-07, task 4 |
| Sidebar counter | `0 / 1 / 62` | "1 selected · 1 shown · 62 total" in plain words | F-02 |
| Empty page | "Add documents", "Review (n)" | Adds **"Clear filters"** when any filter is active | F-16 |
| Add | Menu button with 2 items | **Split button**: the main part adds files at once, the arrow has the rest (folder, plugin imports) | Task 2 |
| After adding | Toast "1 documents imported successfully"; document hidden in Review | One document: the **rename window opens on it**. Several: the workspace **shows exactly those documents** ("Showing: Just added" chip), ready for mass rename | F-03, tasks 2 and 3 |
| Selection actions | Icon-only view / rename / delete; mass rename icon menu | **Labelled** "Open", "Rename", "Rename…" (mass), delete stays an icon (destructive, with tooltip); icons only when narrow | F-06 |
| Selection menu | Repository name item; Documents › Annotation › Notes › …; Mass renaming submenu; Copy | **Notes as a section** at the top (Add note, All notes); plugin entries **one submenu per subcategory** (Annotation, Projects, Periodicity…); Mass renaming submenu; Copy names. The repository item goes (it is in the new repository button) | F-08, task 7 |
| Rename window | Suggest menu holds Detect; Rename then "Are you sure?" | **"Fill from document"** button beside Suggest (runs Detect every field); Rename **applies at once** with an **Undo** on the toast | F-15, task 2 |
| Mass rename › Date | Detect on by default, failure → 99991231 | Failure **keeps the file's current date** when it has a valid one; the summary says how many were read, kept and unknown | F-05, task 3 |
| Review | Unknown value in red | Unknown value in a darker red **with a warning icon and a tooltip** naming the field and the fix | F-12, SC 1.4.1, 1.4.3 |
| Narrow (< 720 sp) | Page switcher removed | **`AdwViewSwitcherBar` at the bottom** reveals; header keeps sidebar, repository icon, menu | F-04 |
| First run | Step counter 1/2 → 3/4; Finish on step 2; 0 countries accepted | Counter shows the **whole path from the start** ("Step 1 of 4"); "Next" until the last page; **at least one country** required, with a line saying why | F-09, F-10 |

Unchanged on purpose: the view toggles, the chips row, the bottom-sheet
preview, the Notes and Browser pages, the keyboard shortcuts, the help ids.

## 3. Wireframes

### Main window, wide (≥ 1024 px)

```
┌──────────────────────────────────────────────────────────────────────────┐
│ [▤] [🗀 Family ▾]        [ Documents | Browser | Notes ]           [≡] ‒ □ ✕ │
├───────────────┬──────────────────────────────────────────────────────────┤
│ ⚙          ⌫ │ (Date: 2025 ×) (Sent by: Bank X ×)                       │
│ 🔍 Search…    │ [☰][▦][≡][⇅][🗎]  [Review (2)]   [+ Add|▾] [Open][Rename][🗑]  ⋮ │
│ 2025        ▾ │ ┌──────────────────────────────────────────────────────┐ │
│ Any country ▾ │ │ Date        Country  Group   Purpose  Concept  Sent by │ │
│ …             │ │ 14/03/2025  ES       Finance Invoice  mortgage Bank X  │ │
│               │ └──────────────────────────────────────────────────────┘ │
│ 1 selected · 4 shown · 62 total                                          │
└───────────────┴──────────────────────────────────────────────────────────┘
```

### Main window, laptop (720 to 1024 px)

Same layout; the sidebar is an overlay (already the behaviour of
`AdwOverlaySplitView` when collapsed); selection buttons keep their labels
as long as they fit and fall back to icons with tooltips.

### Main window, narrow (360 to 720 px)

```
┌──────────────────────────────┐
│ [▤] [🗀]                  [≡] │
├──────────────────────────────┤
│ (Date: All ×)                │
│ [☰][▦][≡][⇅][🗎] [2] [+|▾] [⋯]│
│ ┌──────────────────────────┐ │
│ │ 14/03/2025 ES Finance …  │ │
│ └──────────────────────────┘ │
├──────────────────────────────┤
│  🗎 Documents  🌐 Browser  📌 Notes │  ← AdwViewSwitcherBar
└──────────────────────────────┘
```

### Rename window

```
┌ Rename document ───────────────────── [✨ Fill from document] [Suggest ▾] ┐
│ Date      Saturday, 14 November 2026      [20261114] [📅]               │
│ Country                                   [Portugal ▾] [+] [⚑]           │
│ …                                                                        │
│ Current filename  20261114-PT-EDU-TELCO-RCP-GRADES-FAMILY.pdf            │
│ New filename      20261114-PT-EDU-TELCO-RCP-GRADES-FAMILY.pdf            │
│ [Cancel]                                         [Preview] [Rename]      │
└──────────────────────────────────────────────────────────────────────────┘
Toast after Rename:  "Renamed to 2026…FAMILY.pdf"            [Undo]
```

### After adding several documents

```
(Showing: Just added (20) ×)
[☰][▦][≡][⇅][🗎]  [Review (20)]  [+ Add|▾] [Rename… ▾] [🗑]
 20 rows, all selected
Toast: "20 documents added. Name them with Rename…"
```

### Empty page with filters active

```
              🔍
      No documents found
 Try a different search, clear the filters or add new documents
        [ Clear filters ]   [ + Add documents ]   [ Review (2) ]
```

### First run

```
Welcome          Step 1 of 4   [Next]
Create           Step 2 of 4   [Back] [Next]   (Next off until a name ≥ 2 characters)
Countries        Step 3 of 4   [Back] [Next]   (Next off until ≥ 1 country, with a line saying so)
Summary          Step 4 of 4   [Back] [Finish]
```

## 4. Settings

Application settings already follow the HIG preferences layout and stay as
they are. Repository settings keep their three tabs. Two changes reach them
indirectly: switching repository is no longer only an application setting
(it is the header button), and the sidebar gear says "Repository settings".

The two-list vocabulary editor (F-17) is **not** replaced in this round;
see section 7.

## 5. Plugin contribution model in the new layout

The `MiAZPlugin` helper API does not change. Where contributions land:

| Helper | Where it lands now | After |
|---|---|---|
| `install_menu_entries` / `install_menu_entry(category, subcategory)` | Selection menu › Category › Subcategory › entry | Selection menu › **Subcategory** › entry. The category stays in the plugin metadata and still groups the Plugins tab; only the menu drops a level. `app.install_plugin_menu(category, subcategory)` keeps its signature and returns the subcategory submenu as before |
| Import plugins | Add menu items | The Add split button's arrow menu, below the two core entries |
| `add_headerbar_widget` | Header bar start/end | Unchanged; the repository button sits before plugin widgets on the left |
| `add_workspace_page` | Page switcher | Page switcher, and the bottom switcher bar when narrow (both read the same `AdwViewStack`, so plugin pages appear in both for free) |
| `add_sidebar_widget`, `add_sidebar_dropdown` | Sidebar | Unchanged |
| `register_document_tab` | Rename window tabs | Unchanged |
| `rename-dialog-built` signal | Header of the rename window | Unchanged; "Fill from document" is packed before anything a plugin adds |

No shim is needed: no helper is renamed or removed, and a plugin that walks
`workspace-menu-plugins-<category>` keys directly still finds a `Gio.Menu`
under that key (it is no longer appended to the visible menu, which the
plan names as the one observable change for out-of-tree plugins).

## 6. Alternative direction considered: a navigation sidebar

Replace the filter sidebar with a GNOME Files–style navigation sidebar
(`AdwNavigationSplitView`): Repositories at the top, then "All documents",
"Just added", "Review", "With notes", saved searches, and the vocabularies
(Countries, Senders…) as expandable sections, each value a row that filters
the list. Filters other than the selected row would move into a search bar
with chips (`GtkSearchBar` + entry with filter tokens).

| | Navigation sidebar | Repair (recommended) |
|---|---|---|
| Discoverability of Review, Just added, repositories | Very good: they are places | Good: buttons and chips |
| Combining filters (sender **and** year **and** purpose) | Weak: one row is selected at a time, the rest goes to a search syntax people must learn | Strong: every field has its control |
| Cost | Rewrite of sidebar, workspace filter wiring, `set_query`, help pages, ~40 UI tests | Local changes in eight modules |
| Plugin impact | `add_sidebar_dropdown` has no natural place; needs a new contribution type | None |
| Risk to existing users | High: the main screen changes shape | Low |

The navigation sidebar is the better long-term shape for very large
repositories, and nothing in this proposal blocks it. It is not the
recommendation now because task 4 (combine three filters) gets worse, and
the targets can be met without it.

## 7. Findings and where they go

| Finding | Sev | Addressed by | Status in this round |
|---|---|---|---|
| F-01 Clear is not all | 4 | Clear → All documents | Fix |
| F-02 Start shows 1 of 62, state hidden | 3 | Start on All; counter in words; repository button | Fix |
| F-03 Added document vanishes | 3 | Open rename / show "Just added" | Fix |
| F-04 Switcher gone when narrow | 3 | `AdwViewSwitcherBar` | Fix |
| F-05 Mass date overwrites good dates | 3 | Keep current date on failure | Fix |
| F-06 Icon-only selection verbs | 3 | Labels when wide | Fix |
| F-07 No calendar year filter | 3 | Year entries in Date | Fix |
| F-08 Menu three levels deep | 2 | Notes section; one level for plugins | Fix |
| F-09 Assistant miscounts | 2 | Full step count | Fix |
| F-10 Zero countries accepted | 2 | Require one | Fix |
| F-11 Switching hidden | 2 | Repository button | Fix |
| F-12 Review by colour only | 2 | Icon + tooltip + contrast | Fix |
| F-13 Labels disagree | 2 | Tooltip; distinct clear icon | Fix |
| F-14 Sidebar of equal weight | 2 | — | **Deferred.** Worth doing with real users watching; reordering controls people already use, without that evidence, risks making task 4 slower. The year entries and words-not-digits counter cut the most frequent confusion |
| F-15 Detect buried | 2 | "Fill from document" button | Fix |
| F-16 Empty page has no clear | 2 | Clear filters button | Fix |
| F-17 Two-list vocabulary editor | 2 | — | **Deferred.** It is shared by the assistant, Repository settings and Repository management (`widgets/selector.py`); replacing it is a project of its own (a list of rows with switches and search). Not on any target task path after F-10 is fixed |
| F-18 Mixed dialog styles | 1 | Red Cancel → plain | Partial: the destructive colour goes from plain Cancel buttons; layout unification deferred |
| F-19 Tab trap in chips | 2 | Chips row not a focus stop of its own | Fix, confirm on desktop |
| F-20 Wording | 1 | ngettext, tooltip grammar | Fix |
| Contrast (headers 2.2, red 3.6, intro 3.2) | 3 | CSS colours | Fix |
| Chip targets 20 px | 2 | min-height 24 px | Fix |

## 8. Expected paths after the change

Counted the same way as the baseline (A = pointer actions, S = surfaces),
assuming the sidebar is open where a task needs it, as the baseline did.

| Task | Baseline | Target | Expected |
|---|---|---|---|
| 2 Add one PDF and file it | ~19 A, 7 S | ≤ 10 A, ≤ 4 S | Add (1), pick + Open (2), Fill from document (1), Group (2), Purpose (2), Rename (1) = **9 A**; header, chooser, rename window = **3 S** (plus the dropdown popovers, which the baseline did not count either) |
| 3 Add 20, fix dates | ~10 A | ≤ 7 A | Add ▾ (1), From a directory (1), pick folder + Open (2), Rename… (1), Date (1), Apply (1) = **7 A** |
| 4 Invoices from one sender in 2025 | 6 A, no exact year | ≤ 6 A with a year | Sent by (2), Purpose (2), Date › 2025 (2) = **6 A** |
| 5 Clear all filters | 3 A, not all | 1 action → all | Esc or the sidebar button = **1 A** |
| 7 Attach a note | 8 A, 3 levels | ≤ 4 A, ≤ 1 level | Right-click (1), Add note (1), save (1) + typing = **3 A** |
| 9 Switch and back | 8 A, 6 S | ≤ 4 A | Repository button (1), pick (1), twice = **4 A** |
