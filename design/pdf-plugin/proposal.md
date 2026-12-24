# PDF operations in MiAZ: feasibility and proposal

Date: 2026-12-24. Studied on branch `0.6-projects` at `ce0767e`.

**Status: not started, kept for later.** Nothing here is implemented. The
decisions in section 7 are recommendations that still need an answer.

**Conclusion:** feasible, as a bundled plugin called `MiAZPDF`. Most of what
it needs is already in 0.6. Two things are missing: the AppImage has no PDF
library, and a plugin cannot add an action to the project page.

## 1. What it would do

- **Merge** the selected documents into one PDF, in an order the user chooses.
- **Split** a PDF by page ranges, or every N pages.
- **Compose** a new PDF from pages of several documents, picked from
  thumbnails: choose, reorder, rotate.
- **Command line**: `miaz pdf-merge` and `miaz pdf-split`, declared as plugin
  `Operations` the way MiAZOCR declares `miaz ocr`.

Originals are never modified. Every result is a new document.

## 2. PDF engine: pikepdf

| Candidate | For | Against |
|---|---|---|
| **pikepdf** (recommended) | Joins, splits, reorders and rotates. Already installed through `ocrmypdf` on Ubuntu | Compiled; absent from the AppImage |
| pypdf | Pure Python, no dependencies. `append` kept bookmarks | One more package to declare. Two forms with the same field name collided: only one value was readable |
| `pdfunite`, `pdfseparate` | In poppler-utils, already a dependency | No rotation. `pdfunite` refused a password-protected file |

### Where it comes from

- **deb and rpm**: `ocrmypdf` is a hard dependency of both. On Ubuntu it
  depends on `python3-pikepdf`: 8.7.1 in 24.04, 9.5.2 in 25.10, 10.3.0 in
  26.04. Fedora and Debian were not checked. Declare pikepdf itself in
  `debian/control` and `miaz.spec` rather than rely on `ocrmypdf` for it.
- **AppImage**: it carries neither. `build_in_container.sh` would have to
  install `python3-pikepdf` and pass its compiled modules, and those of lxml
  and Pillow, to `quick-sharun`. The size this adds was not measured.
- **Missing at run time**: refuse activation with install instructions, as
  MiAZOCR does. Do not hide it behind a silent `except ImportError`.
- `tests/test_packaging_tools.py` checks command line tools only, so it would
  not notice an undeclared Python module. Extend it.

### Prototype results

Generated PDFs, pikepdf 10.19.0 from PyPI, Python 3.13. No real scans, and
nothing was run inside MiAZ.

| Test | Result |
|---|---|
| Pick, reorder and rotate pages from two PDFs | Works, the text stays searchable |
| Join 100 files into 500 pages | 0.04 s |
| Render 500 thumbnails, 200 px, with `pdftoppm` | 0.9 s; simple pages, so expect scans to be slower |
| Password-protected file | `PasswordError`, so MiAZ can ask for the password |
| File with its last 300 bytes cut off | Opened and repaired, 5 pages of 5 |
| Bookmarks and form fields, `pages.extend()` | Lost |
| Bookmarks and form fields, `add_pages_from()` | Kept; a repeated field name is renamed |
| Creation date | Lost with both |

`Pdf.add_pages_from()` is missing in 10.0.0 and 10.5.0 and present in 10.19.0,
so none of the distribution packages above has it. The first version should
use `pages.extend()` and warn when a source has a form or bookmarks. Check
again before starting: distributions may have caught up.

Digital signatures were not tested, but a signature covers the bytes of the
original file, so it cannot stay valid in a new one. Warn about this too.

## 3. How a result enters the repository

1. Write the PDF to a temporary folder, under a complete seven-field name.
2. Add it with `importer.import_paths()` (`MiAZ/backend/importer.py`). It
   needs no GTK, so the window and the command line share it. It finds a free
   name when one is taken and returns the names written.
3. It emits `filename-added`, which everything else already listens to.

Do not use the desktop service's `import_paths()`: for a large file it works
in the background and returns `None`, so the plugin would not learn the names
it needs for section 4.

**Name.** Start from the fields of the first source and let the user edit
them. Take the date from the name too, since the new file carries no creation
date and `filename_guess_date` would have nothing to read. Copying
`/CreationDate` from the first source is a cheap extra.

**Long work** goes through the `progress` service with `cancellable=True`.

## 4. Projects

| Integration | What it uses | Core change |
|---|---|---|
| A result joins the project being worked on | `MiAZProjects._on_filename_added` | None, already automatic |
| A result joins the projects of its sources, offered as ticks | `store.projects_of(item)`, `store.add(key, names)` | None |
| A split part fills an expected document, such as the invoice in a scanned bundle | `store.link(key, expected_id, name)` | None |
| "Merge into one PDF" in the project's menu | new hook, below | **Small** |
| Export a project as one PDF with an index page | the same hook, plus building the index | **Small** |

### The hook

`MiAZProjectView._build()` writes the project menu by hand and there is no
registry behind it. Add a helper to `MiAZPlugin`, for example
`add_project_action(name, label, callback)`, with `callback(project, items)`.
Like the other helpers, the plugin system must record it and remove it when
the plugin is unloaded. Until then the same is possible in two steps: show the
project's documents, select them, merge.

### Two traps

**Rules match the result as well.** A result that keeps its source's fields
matches the same project rules. The project then holds the merged PDF and its
originals, and exports both. The dialog should offer to take the originals out
of the project. `store.remove()` does it properly: one that a rule matches
goes on the `excluded` list, so it does not come back.

**Expected documents reopen.** `store.remove()` also unlinks the document from
the expected entry it fills, which goes back to missing. Before removing an
original, `link()` its entry to the merged PDF. That covers one entry only:
`link()` takes the document out of any entry it filled before, so one PDF
cannot stand for two expected documents. When the originals fill several, keep
them in the project, or change that rule in `backend/projects.py` first.

## 5. Shape of the plugin

```
data/resources/plugins/MiAZPDF/
├── icon.svg            one colour, 16 px grid
├── miazpdf.plugin
├── miazpdf.py          menu entries, dialogs, the command handlers
└── pdfops/
    ├── ranges.py       "1-3,7,10-" to page numbers; no GTK, no pikepdf
    ├── engine.py       merge, split, compose; no GTK
    └── composer.py     the page picker (step 2)
```

- **Category**: none fits. Add a subcategory, such as `Pages`, under
  `Documents` in `plugin_categories` (`MiAZ/backend/plugins.py`), marked with
  `N_()`.
- **Thumbnails**: `backend/thumbnails.py` renders the first page only. The
  composer needs a page number, in the `pdftoppm` call and in the cache key.
- **Also needed**: a help page `plugin-miazpdf.md` and its id in
  `contract.txt`, `reference-command-line.md`, the `dev-plugins.md` entry for
  the hook, `po/POTFILES`, and the plugin lists in `AGENTS.md`, `README.md`
  and the plugin tests.

## 6. Order of work

1. **Merge and split.** `ranges.py` and `engine.py` with unit tests, the two
   dialogs, both commands, project ticks and expected documents, packaging for
   deb, rpm and AppImage, the help page.
2. **The page composer.** The largest part: thumbnails for any page and a grid
   with drag to reorder.
3. **Project page.** The hook, "Merge into one PDF", and export as one PDF.

Tests that matter most: a password-protected source, a damaged one, a form,
overlapping and out-of-range pages, a name already taken, cancelling halfway,
and both traps in section 4.

## 7. Open decisions

| Question | Recommendation |
|---|---|
| Plugin or core? | Plugin, with only the project hook in core |
| Is step 1 useful without the composer? | Yes. If composing pages is the main need, build it right after `engine.py` |
| What happens to the originals after a merge? | They stay in the repository; ask only about taking them out of the project |

## 8. Before starting

- Check pikepdf in the supported Fedora and Debian releases, both the version
  and whether `add_pages_from()` is there.
- Build a trial AppImage with pikepdf and note the size.
- Time the thumbnails on real scans.
- Confirm that sections 3 and 4 still match the code.
