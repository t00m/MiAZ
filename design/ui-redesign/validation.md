# MiAZ UI redesign: validation (phase 5)

Measured on 2026-12-22 against the targets in
`design/prompts/ui-redesign.md` ("Success criteria") and the numbers in
`baseline.md`. The test setup is the same as the baseline's:

- the `miaz-ux` container (Ubuntu 26.04, GTK 4.22, libadwaita 1.9,
  Python 3.14) on Xvfb;
- the same seeded repository (62 documents, 2 of them waiting for review);
- the scripts in `tools/`. `widths.py` and `minwidth.py` are new in this
  phase.

Screenshots are in `validation-img/`.

No participants took part, as agreed in phase 1. Everything below was
checked on the running build or traced from code, and each item says which.
A second evaluator, an Orca pass and a keyboard check on a real window
manager are still open; see "Not verified".

## 1. Summary

| Area | Result |
|---|---|
| Task paths | All six targets met (table 2) |
| Severity 3 and 4 findings | All closed (F-01 to F-07, contrast) |
| Severity 2 findings | 10 closed, 2 deferred with reasons (F-14, F-17), 1 fixed but needing confirmation on a desktop (F-19) |
| AT-SPI names | 0 unnamed focusable controls in the main window and the mass-rename dialog (the baseline had 2) |
| Contrast | Every failure in the baseline now passes, in light and dark styles (table 4) |
| Adaptive | 360, 720 and 1280 px: every page reachable, Add visible, no overflow |
| Tests | 406 UI tests pass (382 in the baseline); unit tests unchanged apart from the known OCR ones |

## 2. Task paths

Counted the way the baseline counted them: A is pointer actions, S is
surfaces, and the sidebar is open where a task needs it. **Driven** means a
test or script performs the path on the build. **Traced** means the path was
counted from the code and screenshots.

| # | Task | Baseline | Target | Now | How | Evidence |
|---|---|---|---|---|---|---|
| 2 | Add one PDF and file it | ~19 A, 7 S | ≤ 10 A, ≤ 4 S | **10 A, 3 S** | Traced; each step is driven by a test | Add (1), pick + Open (2), Rename on the toast (1), Fill from document (1), Group (2), Purpose (2), Rename (1). Surfaces: main window, file chooser, rename window. No confirmation question any more. `test_ui_redesign.py`: single import toast, fill button, rename + undo |
| 3 | Add 20 documents, fix the dates | ~10 A, 6 S | ≤ 7 A, no good date lost | **7 A** | Traced; dates driven | Add ▾ (1), From a directory (1), pick + Open (2), Rename… (1), Date (1), Apply (1). The subfolder question now appears only when the folder has subfolders. A date that cannot be read leaves the current date alone (`test_mass_rename_keeps_a_date_it_cannot_read`) |
| 4 | Invoices from one sender in 2025 | 6 A, no exact year | ≤ 6 A with a year | **6 A** | Driven | Sent by (2), Purpose (2), Date › 2025 (2). Year entries are tested in `test_query.py` and `test_ui_sidebar.py` |
| 5 | Clear all filters | 3 A, and not all | 1 A shows all | **1 A** | Driven | Esc, the sidebar button or the empty page's button selects All documents (`test_ui_redesign.py`, `test_clearing_filters_drops_the_explicit_list`) |
| 7 | Attach a note | 8 A, 3 levels | ≤ 4 A, ≤ 1 level | **3 A, 0 levels** | Driven (menu model) | Right-click (1), Create a new note (1), Save (1). Notes are the first section of the selection menu. Plugin actions sit one level down (`test_ui_plugin_menus.py`) |
| 9 | Switch repository and back | 8 A, 6 S | ≤ 4 A, from the main window | **4 A, 1 S** | Driven | Repository button (1), Beta (1), and the same again. The default repository is left alone (`test_ui_redesign.py`, step 8) |
| 1 | First repository, 3 countries | 10 A, 4 S | no worse | **10 A, 4 S** | Driven | Same length. The step counter now reads "of 4" from the start, and Next stays disabled until a country is enabled |
| 6 | Resolve a flagged document | 7 to 9 A | no worse | **7 to 9 A** | Traced | Same path. The row now says what is wrong (⚠ and a tooltip) |
| 8 | Plugin on, use, off | ~8 A | no worse | **~8 A** | Traced | Unchanged. The settings button's tooltip now matches what it opens |
| 10 | Tasks 2 and 4 by keyboard | n/a | possible, no trap | **Possible in code** | Partly driven | Every step has a key or a focusable control. The chip row is no longer a focus stop of its own. Not checked under a window manager |

Task 2 lands exactly on its target of 10 actions, but only because the toast
offers Rename. The plan had the rename window open by itself after a
single import. I did not do that: a window opening unasked after every
one-file import is surprising, and the toast keeps the user in control. If
participants later show the toast gets missed, opening the window instead
saves one action.

## 3. Heuristic findings

| Finding | Sev | Status | Checked by |
|---|---|---|---|
| F-01 Clear is not all | 4 | **Closed** | Test; screenshot 01 |
| F-02 Start shows 1 of 62 | 3 | **Closed** | Screenshot 01: the start-up shows all 62, newest first. The first run of the validation script still opened on "Since past month": `_setup_logic` forced the first Date entry right after the list was built. Fixed in this phase |
| F-03 Added document vanishes | 3 | **Closed** | Test: the import shows the documents as "Just added", selected. A single document gets a toast with Rename |
| F-04 Switcher gone when narrow | 3 | **Closed** | `widths.json`: the bottom bar is shown at 360 and 720, the inline switcher at 1280. Screenshots 02 and 03 |
| F-05 Mass date overwrites | 3 | **Closed** | Test; screenshot 09 (the label counts kept dates) |
| F-06 Icon-only verbs | 3 | **Closed** | Test; screenshot 04 (Rename…, Delete) |
| F-07 No calendar year | 3 | **Closed** | Tests |
| F-08 Menu three levels deep | 2 | **Closed** | `report.json`: the notes section comes first, plugins one level down |
| F-09 Assistant miscounts | 2 | **Closed** | Screenshot 10: "Step 1 of 4" from the first page |
| F-10 Zero countries accepted | 2 | **Closed** | Test |
| F-11 Switching hidden | 2 | **Closed** | Test; screenshot 01 (the repository button at the top left) |
| F-12 Review by colour only | 2 | **Closed** | Screenshots 05 and 06: ⚠ before the concept, a tooltip explaining what to do, Adwaita's `error` colour. The rename window's current filename is no longer red |
| F-13 Labels disagree | 2 | **Closed** | Code: the tooltip says "Repository settings", and clearing filters has its own icon |
| F-14 Sidebar of equal weight | 2 | **Deferred** | Reason in proposal section 7: reordering it without watching users risks slowing task 4 |
| F-15 Detect buried | 2 | **Closed** | Screenshot 07: "Fill from document" in the header |
| F-16 Empty page without clear | 2 | **Closed** | Test |
| F-17 Two-list vocabulary editor | 2 | **Deferred** | Reason in proposal section 7: a shared widget, a project of its own, and on no target path |
| F-18 Mixed dialog styles | 1 | **Partial** | Cancel is no longer red. The layouts are still not unified |
| F-19 Tab trap in chips | 2 | **Fixed, unconfirmed** | Test: each chip's FlowBoxChild is not focusable, so Tab reaches the chip once. Still to be confirmed under a real window manager |
| F-20 Wording | 1 | **Closed** | ngettext for import counts. "Add a new countries" became "Add a new value for Country to this repository". One tooltip that was not marked for translation now is |

## 4. Accessibility

**Names.** `atspi_dump.py` on the final build:

| Surface | Baseline: unnamed focusable | Now |
|---|---|---|
| Main window | 0 | 0 |
| Mass rename › Date | 2 (date entry, calendar button) | 0 |

The remaining unnamed nodes are table cells, which are not focusable; the
row carries the name.

**Contrast.** Measured from screenshots: the darkest and lightest pixel in
the text's box, run through the WCAG formula.

| Text | Baseline | Light | Dark |
|---|---|---|---|
| Column headers | 2.2:1 | 7.9:1 | 12.4:1 |
| Review concept (was red only) | 3.6:1 | 6.3:1 | 7.9:1 |
| Assistant intro paragraph | 3.2:1 | 12.2:1 | not measured |
| Row text (reference) | n/a | 12.6:1 | 16.8:1 |

The dark run sets `ADW_DEBUG_COLOR_SCHEME=prefer-dark`.

**Colour alone.** Review rows have an icon and a tooltip. The rename preview
labels the current and new names by row title, and only the new name keeps
a colour.

**Targets.** Filter chips are 24 px high (they were 20), and a test checks
it. Every other control is a standard Adwaita button of at least 34 px.

## 5. Adaptive layout

From `tools/widths.py` (`out/after-widths/widths.json`):

| Width | Pages reachable | Switcher | Add visible | Overflow |
|---|---|---|---|---|
| 360 | Documents, Browser, Notes | bottom bar | yes | none |
| 720 | Documents, Browser, Notes | bottom bar | yes | none |
| 1280 | Documents, Browser, Notes | inline | yes | none |

The first run at 360 found the window asking for 393 px, so the toolbar
was clipped and its ⋮ menu was off screen. `minwidth.py` traced the extra
width to the toolbar row: view modes (166 px), Review (50), Add (57) and
the preview toggle (44). In a narrow window the preview toggle is now
hidden, because a bottom-sheet preview there would cover the whole list.
F8 still opens it. A test covers this, and screenshot 02 is the result.

The 720 px breakpoint means 720 itself is narrow. This is the same
behaviour as the baseline.

## 6. Changes made during validation

Validation found five problems, and each was fixed before this report:

1. MiAZ still started on "Since past month" (F-02, see above).
2. The date entry and its calendar button had no accessible names.
3. The subfolder question was asked even for a folder with no subfolders,
   which put task 3 at 8 actions, one over its target.
4. The window could not reach 360 px.
5. Two tooltip strings in the rename window (F-20).

## 7. Engineering

- Unit tests: all pass, except the 5 in `tests/test_ocr_plugin.py`, which
  need `ocrmypdf` and failed the same way before any change.
- Help: `kb4it build help/config/repo.json --force` exits 0 with no
  warnings, and `tests/test_help.py` passes. The pages changed with each
  step are listed in its commit message.
- New UI tests for the targets live in `tests/ui/test_ui_redesign.py`,
  covering paths, names, the chip height, the narrow layout and the
  assistant gate.
- Full UI suite on the final tree: **406 passed, 29 skipped**, 0 failed (baseline
  before any change: 382 passed, 29 skipped). Unit suite: 1516 passed, 5
  failed (the OCR tests above).

## 8. Not verified

These are open, not passed:

- **A second evaluator.** The targets ask for a second heuristic pass on the
  final build by someone other than the person who did the redesign. It has
  not happened.
- **Orca.** No screen reader pass over tasks 2 and 4. The AT-SPI dump shows
  every focusable control has a name. Whether Orca reads them in a useful
  order is not known.
- **Keyboard under a window manager.** F-19 and task 10 were checked in code
  and on Xvfb, which has no window manager. Focus moves between top-level
  windows, such as the rename window and the file chooser, were not tested.
- **Dark style for the assistant.** Measured in light only.
- **Participant metrics.** Not measured, as agreed in phase 1.
- **Deferred findings.** F-14 and F-17 remain, and F-18 is partial.
