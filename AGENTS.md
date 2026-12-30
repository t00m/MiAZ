# MiAZ,  Personal Document Organizer

> App ID: `io.github.t00m.MiAZ` | License: GPL v3 | Repo: https://github.com/t00m/MiAZ

## Rule for every code change: keep the help current

This applies to every session and every contributor working in this repository.

Whenever a change touches code (anything under `MiAZ/`, `data/resources/plugins/`,
`scripts/`, `meson.build` or the packaging), check before committing whether the
help in `help/source/` needs an update, and make it in the same commit:

1. **User pages**: does the change alter what a user sees or does? A new or
   renamed action, label, menu path, shortcut, dialog, setting, default, file
   location, or a behaviour a page describes. Update the page that covers it,
   or add one. A new plugin gets its own page (`plugin-<module>.md`).
2. **Developer pages** (`dev-*.md`, section "Developers"): does the change alter
   how MiAZ is built, run, tested, laid out or extended? A new service, signal,
   plugin helper, layer rule, check, command, dependency or minimum version.
   Keep them to the essentials; `AGENTS.md` remains the full reference.
3. **Help ids**: code that opens the help (`actions.open_help(...)`, a plugin
   `Help=` link) needs its id in `help/config/contract.txt`.
4. **Build it**: `kb4it build help/config/repo.json --force` with no warnings,
   and `python -m pytest -q tests/test_help.py`.

If nothing in the help is affected, say so in the summary of the change, so the
check is visible rather than assumed. `tests/test_help.py` catches the
mechanical part (page metadata, the shortcut table, plugin help ids); whether a
page still tells the truth is the judgement this rule asks for.

## Git workflow

This applies to every session, local or online.

- Commit when a piece of work is done, and push the current branch to `origin`.
- Commit messages are one line, in Conventional Commits form:
  `type(scope): description`. No body and no trailers.
- Do not create branches on your own. An online session that is given its own
  branch works on that one.
- Never force push or delete remote branches without asking.
- Tags, packages and releases wait until the user asks for them.
- Never commit `.claude/`.

## What MiAZ does

GTK4/Libadwaita desktop app that organises personal documents by enforcing a strict 7-field filename convention:

```
{date}-{country}-{group}-{sentby}-{purpose}-{concept}-{sentto}
```

Example: `20240315-ES-HOU-BANKNAME-INV-Q1invoice-JOHNDOE.pdf`

**The directory is the database**,  no SQLite, no external DB.

## Tech stack

| Layer | Technology | Min version |
|---|---|---|
| Language | Python | 3.9 |
| GUI toolkit | GTK | 4.10 |
| GNOME style | Libadwaita | 1.7 |
| Python–GTK bindings | PyGObject | 3.50 |
| Embedded web | WebKitGTK | 6.0 |
| Build system | Meson + Ninja | 1.5.1 |
| Distribution | deb / rpm / AppImage (native). Flatpak is deprecated | n/a |
| i18n | gettext | n/a |

## Repository layout

```
MiAZ/
├── AGENTS.md                     ← This file (AI context, read first)
├── MiAZ/                         ← Python package
│   ├── __init__.py               ← Package marker
│   ├── miaz.py                   ← Entry point (MiAZ class, main)
│   ├── env.in                    ← Environment template → env.py (meson-generated)
│   ├── backend/                  ← Business logic (no GTK/Adw widgets; GObject signals OK)
│   │   ├── config.py             ← MiAZConfig + subclasses, MiAZConfigStore (per repo)
│   │   ├── conversation.py       ← Conversation, Message (documents as an exchange)
│   │   ├── gate.py               ← UpdateGate (reference-counted refresh suspension)
│   │   ├── help.py               ← help_uri, is_help_uri (where the user help is, by help id)
│   │   ├── icons.py              ← icon names, file type families, is_single_colour
│   │   ├── crash.py              ← console/log-only excepthook (install_backend_excepthook)
│   │   ├── daycount.py           ← documents per day and month layout (Calendar view)
│   │   ├── doctor.py             ← Finding + the repository health checks, in one pass
│   │   ├── dr.py                 ← MiAZDR (disaster recovery / backup)
│   │   ├── duplicates.py         ← find_duplicates (documents with identical content)
│   │   ├── extract.py            ← ExtractResult, extract (local, non-AI text extraction)
│   │   ├── index.py              ← MiAZDocumentIndex (the parse: filename → MiAZItem)
│   │   ├── jobs.py               ← MiAZJobQueue (what runs in the background)
│   │   ├── log.py                ← MiAZLog (colored logging), debug_requested
│   │   ├── narrative.py          ← describe, Matters (a document told in words)
│   │   ├── projectnotes.py       ← ProjectNotes (notes on a project), notes_of_documents
│   │   ├── projectexport.py      ← a project as a ZIP or folder with an index
│   │   ├── projects.py           ← Project, Task, ProjectStore, TemplateStore, migration
│   │   ├── query.py              ← DocumentQuery (the workspace filter, as a value)
│   │   ├── tasks.py              ← run_in_background (thread + GLib.idle_add)
│   │   ├── models.py             ← MiAZItem, Country, Group, etc. (GObject models)
│   │   ├── repository.py         ← MiAZRepository (CRUD on file-based repo), REPO_FORMAT
│   │   ├── secrets.py            ← plugin secret storage (libsecret, keyring fallback)
│   │   ├── status.py             ← MiAZStatus (IntEnum: RUNNING=0, BUSY=1)
│   │   ├── thumbnails.py         ← thumbnail_for, cached_thumbnail (preview image paths;
│   │   │                          the decoded images live in frontend widgets/thumbnailcache.py)
│   │   ├── util.py               ← MiAZUtil (file ops, JSON, normalization)
│   │   ├── venv.py               ← MiAZVenv (per-user venv for plugin dependencies)
│   │   ├── vocabhealth.py        ← what is wrong with a repository's vocabulary
│   │   ├── vocabulary.py         ← translatable labels for the built-in vocabularies
│   │   ├── watcher.py            ← MiAZWatcher (filesystem monitor)
│   │   └── webserver.py          ← MiAZWebServer (minimal static localhost HTTP server)
│   └── frontend/
│       ├── console/              ← Headless command line (no GTK, ever)
│       │   ├── app.py            ← MiAZConsoleApp (util + repo + index, nothing else)
│       │   └── cli.py            ← argparse, search and repos, three renderers
│       └── desktop/
│           ├── app.py            ← MiAZApp(Adw.Application)
│           └── services/
│           │   ├── actions.py    ← MiAZActions (shortcuts dialog behind ADW_SHORTCUTS_DIALOG)
│           │   ├── crash.py      ← MiAZCrashHandler (GUI crash dialog + excepthook)
│           │   ├── dialogs.py    ← MiAZDialog, MiAZWindowDialog, MiAZDialogAdd, MiAZDialogAddRepo
│           │   ├── doctabs.py    ← MiAZDocumentTabs
│           │   ├── extlibs.py    ← MiAZExtLibs
│           │   ├── massrename.py ← MiAZMassRename (core mass-rename service + menu)
│           │   ├── factory.py    ← MiAZFactory (widget factory)
│           │   ├── icm.py        ← MiAZIconManager
│           │   ├── importdoc.py  ← MiAZImportDoc (core add-document service + menu items)
│           │   ├── pluginsystem.py ← MiAZExtension, MiAZPlugin, MiAZPluginSystem
│           │   ├── progress.py   ← MiAZProgress
│           │   ├── projects.py   ← MiAZProjects (filter, menu, work on a project)
│           │   ├── shortcuts.py  ← the key table and the registry that holds it
│           │   └── workflow.py   ← MiAZWorkflow (repo switching lifecycle)
│           └── widgets/
│               ├── assistant.py, browserpage.py, button.py, calendarview.py, chip.py
│               ├── columnview.py, configview.py, contextclick.py, conversationview.py
│               ├── dateentry.py, docpreview.py, dr.py, filenamesview.py
│               ├── filetypebadge.py, fitbin.py, gridview.py, helpwindow.py, iconstyle.py, mainwindow.py
│               ├── jobindicator.py, markdownview.py, metadatapage.py
│               ├── pages.py, pills.py
│               ├── projectdialogs.py, projectspage.py, projectticks.py, projectview.py
│               ├── rename.py, reposettingspage.py, selector.py
│               ├── settings.py, sidebar.py, sidebarstack.py
│               ├── thumbnailcache.py, timelineview.py, views.py
│               ├── webbrowser.py, window.py
│               └── workspace.py
│                 (no searchbar.py: search is a registered 'searchentry' widget)
├── data/
│   └── resources/
│       ├── plugins/              ← Built-in Peas plugins (19 with .plugin metadata)
│       ├── icons/                ← App icons (scalable + flag SVGs)
│       ├── conf/                 ← 6 default config JSON files (countries, extensions,
│       │                            groups, languages, people, purposes)
│       └── ...
├── data/io.github.t00m.MiAZ.gschema.xml  ← GSettings schema (window geometry; repo config stays in JSON)
├── data/io.github.t00m.MiAZ.metainfo.xml.in
├── flatpak/io.github.t00m.MiAZ.json      ← Flatpak manifest (+ .local.json for local builds)
├── scripts/packaging/            ← AppImage, deb, rpm, win, flatpak build scripts + build_all.sh
├── help/                         ← User help (KB4IT `apphelp` site, published to GitHub Pages)
├── po/                           ← Translations
├── meson.build                   ← Root Meson build file (meson_version >= 1.5.1)
├── meson_options.txt
└── pyproject.toml
```

Two distinct WebKit widgets exist, do not confuse them:
- `widgets/browserpage.py` (`MiAZBrowserPage`): the **Browser page inside the Workspace** (`'workspace-browser'`). Lists plugin-published WWW sites and opens repo documents from `miazdoc:` links. This is the one plugins target.
- `widgets/webbrowser.py` (`MiAZWebBrowser`): a separate generic `WebKit.WebView` placed in the main window's outer `Gtk.Stack` as `'page-webbrowser'` (back/forward/URL bar). General-purpose, not the plugin surface.
- `widgets/markdownview.py` (`MiAZMarkdownView`): a reusable, read-only Markdown viewer. It converts Markdown to themed HTML (via `python-markdown`, with a `<pre>` fallback when that is missing) and renders it in a `WebKit.WebView` with a transparent background, a Copy/Select-All-only context menu, and external link handling. `set_markdown(text)` updates the content. Links open in the system browser, except `miazcmd:` links, which call the optional `on_command` callback so a host can map a Markdown link to an in-app action. Used by the notes views to render the note body in view mode (edit mode keeps the raw Markdown `TextView`).

## Filename convention (core domain)

| # | Field | Typical format | Example |
|---|-------|--------|---------|
| 1 | Date | `%Y%m%d` (conventional, not enforced) | `20240315` |
| 2 | Country | user-defined code (often ISO-3166) | `ES` |
| 3 | Group | user-defined code | `HOU` |
| 4 | SentBy | user-defined code | `BANKNAME` |
| 5 | Purpose | user-defined code | `INV` |
| 6 | Concept | free text (underscores for spaces) | `Q1invoice` |
| 7 | SentTo | user-defined code | `JOHNDOE` |

Separator: `-`. Field index mapping in `MiAZ/backend/models.py`:
```python
Field = {Date: 0, Country: 1, Group: 2, SentBy: 3, Purpose: 4, Concept: 5, SentTo: 6}
```

### Validation is structural only (changed)

`util.filename_validate(doc)` is a **purely structural** check: it returns `True`
when `util.get_fields(doc)` yields exactly 7 **non-empty** fields. It does NOT
check the date format or a fixed country set anymore. Field *values* are
user-defined and repo-relative (countries can be invented and enabled, dates may
follow several patterns), so value validity is decided per field by the Workspace
parser (`_parse_files_worker` in `widgets/workspace.py`): each value is checked
against the enabled config (`config.exists_used`) or, for dates,
`filename_date_human_simple`; anything unknown flags the document for **Review**
(Pending). Helpers:
- `util.get_fields(filename)` → `[date, country, group, sentby, purpose, concept, sentto]`. Strips path + extension at the last dot and **merges hyphenated tail parts back into SentTo** (so a hyphen inside Concept/SentTo and directory hyphens are tolerated).
- `util.filename_is_normalized(name)` → `len(name.split('-')) == 7` (cheap stem check; still used by `MiAZInsights` and `filename_normalize`).

## Architecture

### Layered: Backend (no GTK) → Services (GTK-aware) → Widgets (GTK/Adw)

**Backend** (`MiAZ/backend/`): No GTK/Adw/Gdk widget imports. File I/O, config, models, logging, util. `GObject`/`GLib`/`Gio` are allowed and used on purpose: the backend exposes its events through GObject signals, which is the backend/frontend contract.
- `MiAZConfig` signals: `available-updated`, `used-updated` (both carry the set of keys that changed, or `None` when the previous contents could not be read)
- `MiAZUtil` signals: `filename-added`, `filename-deleted`, `filename-renamed`. Always emitted on the main thread (`MiAZUtil._emit`): immediately when the caller is on it, through `GLib.idle_add` when a worker changed the file
- `MiAZRepository` signals: `repository-switched`
- `MiAZWatcher` signals: `repository-updated`
- `MiAZStats` signals: `stats-updated`
- `MiAZDocumentIndex` signals: `index-loaded`, `index-changed`

**The command line** (`MiAZ/frontend/console/`) is the proof that the layering is
real. `MiAZConsoleApp` (`console/app.py`) provides the six things the backend
asks of an application object (`get_service`, `get_env`, `get_config`,
`get_config_dict`, `connect`, service registration) and registers three
services: `util`, `repo` and `index`. No factory, no dialogs, no plugin system,
no window. `console/cli.py` holds argparse, the `search` and `repos` commands and
the three output renderers.

Two rules keep it honest, both enforced by `tests/test_boundaries.py`:

- Nothing under `frontend/console/` may import Gtk, Adw, Gdk, Pango, GdkPixbuf,
  WebKit or `MiAZ.frontend.desktop`. The command line has to run where there is
  no display.
- The command line writes no filter conditions of its own. Flags map onto
  `DocumentQuery` fields and filtering is `query.matches(item)`, the same call
  the workspace makes, so the two cannot disagree about what a search means.

Choosing a repository goes through `MiAZRepository.use(repo_id=None, path=None)`,
which points the instance at a repository **without** writing `current` into the
application configuration. Writing it is how the desktop app switches, and a
command that did the same would change which repository the window opens next
time. Diagnostics go to stderr (never stdout, which carries results). The console
shows INFO and above; DEBUG goes only to the log file, which keeps everything.
`MIAZ_DEBUG=1` puts DEBUG back on the console, and `log.set_console_level()`
raises the bar further, which is how a command prints results rather than a
startup narration. Each run starts a fresh `~/.MiAZ/var/log/MiAZ.log` and keeps
the run before it as `MiAZ.last.log`.

**The document index** (`backend/index.py`, service `index`) owns the only path
from a filename to a `MiAZItem`. `build_item(filename)` is that path; `reload()`
runs it over the whole repository and `apply_change(path, event, other=None)`
over one file, so the full scan and the incremental update cannot disagree
(`tests/test_index.py::test_incremental_and_full_scan_agree` enforces it). It
also owns the description cache, the field index, the invalid list and the
pending set. Read documents from here, not from `workspace.view.store`:

```python
index = app.get_service('index')
for item in index.documents():      # every MiAZItem, unfiltered
    ...
index.pending()                     # flagged for review
index.document('20240315-ES-...pdf')
```

`index-changed` carries `[(action, payload), ...]` where `action` is `add`,
`update` or `remove`; payload is a `MiAZItem` for the first two and a filename
for `remove`. `apply_change` returns `False` when the caller must fall back to a
full `reload()`, which is the case for a name that still has to be normalized on
disk. `reload()` emits on the calling thread, so a caller running it off the main
loop must marshal the result back itself.

**Services** (`MiAZ/frontend/desktop/services/`): GTK-aware, app lifecycle.
- Registered via `app.set_service('name', instance)` in `MiAZApp._on_activate` (returns the instance)
- Access via `app.get_service('name')`
- Registration order: `crash`, `util`, `icons`, `factory`, `dialogs`, `actions`, `workflow`, `dr`, `progress`, `secrets`, `venv`, `extlibs`, `webserver`, `repo`, `index`, `massrename`, `importdoc`, `notes`, `projects` (early); then `plugin-system` and `theme` (`Gtk.IconTheme`) once the window exists. `massrename` and `importdoc` are registered before the window is built because each builds its menu item(s) in `__init__` (`massrename-menu` widget; `importdoc.menuitem`) that the headerbar consumes when it is constructed.

- `notes` (`services/notes.py`): notes attached to documents, core since 0.3 (it was the MiAZNotes plugin). Owns the four menu actions (`menu()` builds the submenu the main window appends beside mass rename and the clipboard item), the All Notes workspace page, the header bar indicator, the "only documents with notes" sidebar switch and the leftmost workspace column showing a note count. `add_note(document_id, body, category=...)` is the way in for anything filing a note, MiAZOCR and MiAZAIAssistant included; it writes through the store and refreshes the views. The storage itself is `backend/notes.py` (`NotesStore`, `CategoryStore`, `NotesBackup`, `notes_dir`), which has no toolkit in it, so `miaz ocr` files a note with no display. Notes live at `<repo>/.conf/notes/data`. `migrate_notes(repo_docs, log)` gathers them from the two places they have been before, `<repo>/.conf/plugins/MiAZNotes` (the plugin) and `<repo>/.conf/MiAZNotes` (briefly, after becoming core), and is called from `MiAZRepository.load()`, so it runs whenever a repository is opened by either frontend, not only at application start: a command opens one too. It never overwrites, so a name taken at the target arrives beside it with a `-2` suffix, and it removes an old tree only once it is empty. `notes_dir()` and `legacy_notes_dirs()` are the only places these paths are spelled out. The service is registered before `_setup_ui()` so the menu build finds it, and attaches to the workspace later through `_bind_workspace()`, since the workspace does not exist that early. The page (`widgets/notesallview.py`) puts every action in one group, `allnotes`, shared by its bar and its right-click menu; leaving a note being edited saves it. Header values are stored in English and shown through `label_of()`; `canonical()` reads the translated words older versions stored. Notes follow renames through the journal (`follow_renames`, called by `MiAZRepository` on load and on every rename), so `miaz rename` moves them too. **Notes on projects** are `backend/projectnotes.py`: the same files and the same `NotesStore`, one folder per project in `<repo>/.conf/notes/data/projects/<key, percent-encoded>/`, every file named `note_<timestamp>.md`. A folder because `list_for_document` finds notes by prefix, and because `list_all()` reads one level only: neither the documents code nor an older MiAZ sees them as orphans. `Note.project` and `Note.project_title` are set for them, `document_id` is empty, and `Note.about` is whichever applies. The notes of a project's documents are looked up with `notes_of_documents(store, names)`, never copied; `without_ocr()` drops the `OCR` category. Moving a note goes through `ProjectNotes.attach(path, key)` and `attach_to_document(path, store, name)`, not `NotesStore.attach`: they remove the folder of a project whose last note has gone, which frees its key. `ProjectStore.delete` leaves the notes and writes the title beside them (`remember`), and `ProjectStore.create` never reuses a key that still has notes. `notes.notes_of_project(project, items)` returns both lists. `notes-changed` is emitted from `_refresh_notes_filter`, which every change goes through.
- `projects` (`services/projects.py`): projects, core since 0.6 (it was the MiAZProjectMgt plugin). The data is `backend/projects.py`, with no toolkit in it: one `Project` per file in `<repo>/.conf/projects/<KEY>.json`, read and written by a `ProjectStore` that `MiAZRepository.load()` opens as `repository.projects` and disposes on a switch. A project has `members`, all put in by hand, and `tasks`, lines of text with a tick; nothing joins on its own. `Task.document` is the one member the user linked to it, or empty: `store.link` ticks the task and makes the document a member, `store.unlink` unticks it. A document is on one task at most, and whatever takes a member out or renames it goes through `Project.replace_link`. Rules, expected documents and repeating projects were tried during 0.6 and removed as too complicated: do not bring them back. `Task.from_expected` reads the expected documents of those files as tasks, and `RETIRED` names the fields dropped when such a file is saved. Its `notes` attribute is the text the window calls **Description**; real notes are in `backend/projectnotes.py`. A member whose file is gone is kept and shown as lost: nothing drops members on its own. `category` is one name or none, and only lives on the projects that have it: `store.categories()` lists them, `spell_category` gives a typed one the spelling in use, `rename_category` changes or joins them. In the sidebar filter a category is `CATEGORY` plus its name. Renames are followed by the repository, live and through the rename journal, in both frontends. `migrate_projects(conf_dir)` brings over the plugin's `projects.json` once and leaves the old files alone. Templates are app-wide, in `~/.MiAZ/etc/project-templates` (`TemplateStore`). A template has no dates; `add_template` replaces the one with the same name, and `manage_templates` (`widgets/projectdialogs.py`) renames and deletes them. `project.due` is the deadline while it still counts, empty once the project is over. The badge of the Projects page (`SOON_DAYS`, `widgets/projectdialogs.py`) and the Calendar view read it, through `with_deadline()` of the service. `new_from(source, key, title, months)` makes the copy, and moves the years written in the tasks. The service owns the sidebar filter, the three menu actions, the rename dialog tab and `work_on(key)` (documents added meanwhile join the project; banner `workspace-project-banner`), and emits `projects-changed`. The page is `widgets/projectspage.py` (list, sorted inside each category by name or deadline: App config `projects-order`) and `widgets/projectview.py` (one project), its forms `widgets/projectdialogs.py`, the tick list shared by the dialog and the tab `widgets/projectticks.py`. `backend/projectexport.py` writes the package and its index. The Oikos totals come from `totals_of(docs)` on that plugin, when it is loaded, and the **Contacts** group from `contacts_of(items)` on MiAZContacts (`Summary` in its `contacts/parties.py`); nothing about contacts is stored in a project. Pressing one calls `show_contact(key)` there. A plugin whose data the page shows calls `projects.details_changed()` after changing it; loading or unloading a plugin does that by itself. `RETIRED_PLUGINS` (`backend/plugins.py`) names plugins that became core; a leftover copy is neither indexed nor loaded.
- `progress` (`services/progress.py`): runs one long operation at a time behind a modal progress dialog. `run(work, title, message='', parent=None, on_close=None)` sends `work(report)` to a worker thread through `run_in_background`, makes `window-mainbox` insensitive, and presents an `Adw.AlertDialog` whose Close response is disabled (and `can_close` off) until the work ends. `report(text, fraction=None)` may be called from the worker: it marshals with `GLib.idle_add`, and a fraction of `None` pulses the bar. Whatever `work` returns is shown as the outcome; the UI comes back and `on_close(ok, result)` runs when the user closes the dialog, not when the work ends. Returns the dialog, or `None` when one is already running. Only the window *content* is disabled, never the window: libadwaita hosts dialogs beside that content, so disabling the window would disable the dialog too. Used by Backup & Restore (`widgets/dr.py`, six operations), by the notes service (three entry points) and by MiAZExport2Dir and MiAZExport2Zip. With `cancellable=True` the dialog has a Cancel button (`progress-cancel`); `work` sees it through `report.cancelled()` and returns what it finished, shown as the outcome. `run_in_background(..., cancellable=True)` is the same for a job in the header bar indicator, which then offers **Stop** (`MiAZJobQueue.cancel`); MiAZOCR uses it. Covered by `tests/ui/test_ui_progress.py`, `tests/ui/test_ui_jobs.py` and `tests/test_jobs.py`.

**Widgets** (`MiAZ/frontend/desktop/widgets/`): All GTK4+Adw widgets.

**Signal map (verified):**

| Emitter | Signals |
|---|---|
| `MiAZApp` (app.py) | `application-started`, `application-finished` |
| `MiAZActions` (actions.py) | `settings-loaded`, `rename-dialog-built` |
| `MiAZAppSettings` / `MiAZRepoSettings` (settings.py) | `settings-loaded` |
| `MiAZProjects` (projects.py) | `projects-changed` |
| `MiAZNotes` (notes.py) | `notes-changed` |
| `MiAZPluginSystem` (pluginsystem.py) | `plugins-updated` |
| `MiAZWorkflow` (workflow.py) | `repository-switch-started`, `repository-switch-finished` |
| `MiAZWorkspace` (workspace.py) | `workspace-loaded`, `workspace-view-updated`, `workspace-view-selection-changed`, `workspace-view-filtered` |
| `MiAZRenameDialog` (rename.py) | `fields-changed` |
| `MiAZConfig` (config.py) | `available-updated` (set), `used-updated` (set) |
| `MiAZConfigApp` (config.py) | `repo-settings-updated-app` |
| `MiAZUtil` (util.py) | `filename-added`, `filename-deleted`, `filename-renamed` |
| `MiAZWatcher` (watcher.py) | `repository-updated` |
| `MiAZRepository` (repository.py) | `repository-switched` |
| `MiAZWindowDialog` (dialogs.py) | `response` (str), `closed` |
| `MiAZDialogAdd` / `MiAZDialogAddRepo` (dialogs.py) | `response` (str) |

### Holding the workspace still during bulk work

Importing twenty documents should refresh the view once, not twenty times. Take a handle from `workspace.suspend_updates()`; every `update()` asked for meanwhile is collapsed into a single refresh when the last holder releases.

```python
with workspace.suspend_updates():
    for path in files:
        util.filename_import(path, target)
    workspace.update()          # recorded, runs once on exit
```

Work that finishes on another thread keeps the handle and releases it from the main loop:

```python
suspend = workspace.suspend_updates()
threading.Thread(target=self._import, args=(paths, suspend), daemon=True).start()
# ...at the end of the worker:
GLib.idle_add(workspace.update)     # ask while still suspended
GLib.idle_add(suspend.release)
```

It is reference counted (`backend/gate.py`), so two plugins working at once do not reopen the gate on each other, and `release()` is idempotent. Keep the handle local to the run and pass it to whatever releases it; never store it on `self`, where a second run started before the first ends overwrites it and the first can no longer be released (`tests/test_boundaries.py` fails on that). This replaced `app.set_status(MiAZStatus.BUSY)`, which was one process-wide flag reset unconditionally by all six of its setters.

**`MiAZStatus` now means one thing only**: `BUSY` says a repository is being loaded or switched, and only `MiAZWorkflow` sets it. Do not use it to suppress refreshes. (`MiAZWatcher` keeps a separate `self.status` for its own internal state; same enum, unrelated.)

### Configuration ownership

A repository's eight configurations (`Country`, `Group`, `Purpose`, `Concept`, `SentBy`, `SentTo`, `Person`, `Plugin`) belong to a **`MiAZConfigStore`** (`backend/config.py`), built by `repository.load()` and disposed when another repository is loaded. Read them the usual way:

```python
config = app.get_config('Country')                    # unchanged; the store publishes here
store = app.get_service('repo').get_config_store()    # when you want the store itself
```

The store also owns the in-memory cache the configs read through, and hands the *same* dict to all eight. That matters because `SentBy`, `SentTo` and `Person` all point their available pool at `people-available.json`, so divergent copies drop each other's entries. It used to be a class attribute on `MiAZConfig`, which shared correctly but never expired, so a repository switched away from was read from the copy cached before the switch. `dispose()` is what ends that lifetime.

`App` and `Repository` are app-scoped, not repo-scoped: they are built in `MiAZApp.set_env()` and keep their own caches.

A plugin subclassing `MiAZConfig` for its own vocabulary (`MiAZPeriodicity`) gets a fresh per-instance cache, which is right: the plugin is re-activated on a repository switch, so its config is rebuilt with it.

### Details columns fit the width

The Details table sits in an `Adw.BreakpointBin` (`workspace-column-fit`), so it reacts to its own width, not the window's. `COLUMN_FIT_STEPS` (`widgets/workspace.py`) lists, widest first, a width in sp and the chooser keys hidden below it (a view attribute, or `extra-<name>` for a column from `add_column`); each step also hides every wider step's columns, and Concept is never listed. `_show_column(key, column, wanted)` is the one place that sets a chooser column's visibility: shown when the user wants it and the width allows it. The chooser state keeps the user's choice; its action is disabled while the width overrides it. A new column that should give way gets a key in a step.

### Documents in words

The Timeline and Conversations views show no thumbnail and read no file. Their text is `describe(item, index.matters())` (`backend/narrative.py`): the seven fields, less the date and the concept or sender when `heading=CONCEPT` (Timeline) or `heading=SENDER` (Conversations) says the heading has them, then where the document sits among those with the same `concept_key` (`backend/conversation.py`): the first word of the concept, plus the second when that is a reference number (four digits or more, not a date) and the first is not. The Conversations view groups by the same key, so the text and the list agree; MiAZRelated has its own, the whole concept. `index.matters()` groups the whole repository, not the filtered set, and is rebuilt on the first ask after the index changes. Each sentence is one msgid with named placeholders, so a translation can reorder it. Only Grid is in `_REMOTE_DISABLED_VIEWS`, since it is the only view that reads files.

### Selection in the views

Details, Grid and Filenames share one `Gtk.MultiSelection`. Timeline has its own order, so it keeps a second one (`marked`) and copies each change across by document id. Conversations marks its bubbles from the shared one, and shows documents the filters leave out, which are not in it and cannot be selected (`miaz-bubble-outside`). A right-click handler calls `select_under_pointer` (`widgets/contextclick.py`) before opening the menu, since GTK selects with the left button only.

`_install_list_shortcuts` puts the LIST keys (F2, Delete, Return, Ctrl+A, Escape) on Details, Grid, Timeline, Conversations and Filenames, one LOCAL controller each. Conversations is a box, not a list, so `_on_thread_key` (capture phase, before those) moves the focus, keeps one Tab stop, and makes sure the focused bubble is the selected one before F2 or Delete acts. `choose_view(name)` is `show_view(name)` plus remembering it as the user's choice (App config `workspace-view`), restored by `_restore_view()` after a repository loads; code that moves the user somewhere calls `show_view`.

### Calendar view

`MiAZCalendarView` (`widgets/calendarview.py`, widget `workspace-calendar`) does not use `workspace.view.filter_model`: it keeps its own `Gtk.FilterListModel` over `workspace.view.store`, filtered by `workspace.matches_ignoring_date(item)`, which is the current query with `ignore_date=True` plus every `register_filter_view` filter. With `ignore_list=True` it also drops the `show_documents` list (`_read_query(include_list=False)`); the calendar asks for that only when the list on the workspace is the very object its own day click set, so a list from elsewhere, such as Repository health's Show, still applies. It refilters on `workspace-view-filtered`, and only while shown. The project dates above it and on the days come from `projects.with_deadline()` and ignore the filters. The counting and month layout are in `backend/daycount.py`. It sets `shows_documents = False`, which any view may do (MiAZContacts does). `set_compact(True)`, from the main window's `narrow`, leaves the concepts out of the month cells. About `shows_documents`: `workspace.view_shows_documents()` then makes the main window hide the actions on the selection.

### Workspace layout

`MiAZWorkspace` (`Gtk.Box VERTICAL`) contains an `Adw.InlineViewSwitcher` + `Adw.ViewStack`:

```
MiAZWorkspace (Gtk.Box VERTICAL)
├── Adw.InlineViewSwitcher        ← tab bar (registered as 'workspace-view-switcher')
├── filter-tags revealer          ← removable chips for the active sidebar filters
└── Adw.ViewStack                  ← page area (get_stack())
    ├── [page 'workspace-default'] ← Documents columnview (always present, accepts dropped files)
    ├── [page 'workspace-browser'] ← built-in Browser page (MiAZBrowserPage, always present)
    └── [page ...]                 ← plugin-added pages
```

**Public API on MiAZWorkspace:**
- `get_stack()` → `Adw.ViewStack`
- `get_view_switcher()` → `Adw.InlineViewSwitcher`
- `add_stack_page(widget, name, title, icon_name=None)` → adds a page, replacing any other child already holding that name
- `get_stack_page(name)` / `remove_stack_page(name)` → takes the page out of the stack, freeing its name
- `show_stack_page(name)` → switches to page by name
- `clear_filters()` → resets every filter control (search, concept, all dropdowns) and refilters once
- `get_workspace_view()` → the `MiAZColumnView` (also reachable as `workspace.view`)
- `is_loaded()` → `bool`, true after workspace is configured
- `reveal_documents(ids, label='')` → goes to the Documents page with those documents selected; narrows the list only when it was hiding one of them

**Dropping files on the Documents page:** `_setup_drop_target()` installs a `Gtk.DropTarget` for `Gdk.FileList` / `Gdk.DragAction.COPY` on the documents page content box (registered as `workspace-drop-target`), not on the whole workspace: dropping on the Browser page or anywhere else in the window does nothing, so the gesture means what it looks like. `enter`/`leave` add and remove the `miaz-drop-active` CSS class (installed once, next to the filter-tag CSS); `drop` maps the `Gio.File`s to local paths (a remote URI gives `None`, which the import reports as failed) and hands them to `importdoc.import_dropped()`. See "Add documents".

### Filtering the Documents view (programmatic)

The active filter is a **`DocumentQuery`** (`backend/query.py`), a dataclass whose `matches(item)` is pure: no widget access, no app access. `MiAZWorkspace._read_query()` builds one from the filter widgets once per pass and `_do_filter_view_main` just calls `matches`. Prefer it over poking the widgets:

```python
from MiAZ.backend.query import ANY, DATE_RANGE, DocumentQuery

workspace = app.get_widget('workspace')
query = DocumentQuery(sentby='BANKNAME', concept='invoice')
workspace.set_query(query)                 # refilters and emits workspace-view-filtered
workspace.show_stack_page('workspace-default')
```

`set_query` writes the query into the sidebar controls and reads it back, so the sidebar and the view agree and the next widget change builds on it. It returns the fields it could not represent, and logs them. `only_ids` has no control: the workspace holds it, as `show_documents()` does, and it shows as a removable tag; unlike `show_documents()`, `set_query` stays on the current view. A query without `only_ids` drops a list shown earlier. `ignore_date` and `ignore_active` are only honoured with `only_ids` (which lifts both); otherwise they come back as unrepresented, and a plugin that needs them uses `register_query_hook`. `get_query()` returns the current one. `to_dict()` / `from_dict()` round-trip through JSON.

To adjust the query the widgets produced rather than replace it, register a hook:

```python
def _adjust_query(self, query):
    if self._project_selected() is not None:
        query.ignore_date = True      # show members whatever their date
        query.ignore_active = True    # ...and whatever their field values

self.workspace.register_query_hook('projects', self._adjust_query)
# in do_deactivate: self.workspace.unregister_query_hook('projects')
```

Use `register_filter_view(name, callback)` when you need an extra condition ANDed in per item, and `register_query_hook` when you need to relax one of the built-in checks. The core `projects` service uses both.

When a plugin's own filter control changes, call `workspace.filters_changed()`: it runs the pass a built-in dropdown runs (refilter, counts, dropdown narrowing, `workspace-view-filtered`) without `update()`'s repository rescan. `clear_filters()` resets every dropdown in `plugin-dropdowns` to index 0, so a filter dropdown's first entry must mean "no restriction". `register_filter_view` conditions are not removed on unload; unregister them in `do_deactivate` and call `filters_changed()` so the documents they hid come back. MiAZOikos's income or expense filter (`oikos/filter.py`) is the small example.

The date starts on `repository.date_preset`: the token stored in the repository's entry of the `Repository` config, else `DEFAULT_OPENING_PRESET` in `backend/query.py`, the last twelve months. It applies on every open and switch, and `date-preset-changed` applies a change at once. `pick_date_preset` widens it when it holds nothing. `clear_filters()` goes to All documents, not to it.

The Documents page itself is a `Gtk.ColumnView` fed by `Gio.ListStore` → `Gtk.FilterListModel` with a single composite filter callback (`_do_filter_view`). The filter widgets stay registered in the app's widget registry:

- `app.get_widget('searchentry')` → free-text search across all fields.
- `app.get_widget('searchentry-concept')` → substring filter on the Concept field; `set_text(...)` triggers a refilter (connected to `changed`).
- `app.get_widget('ws-dropdowns')` → dict of the five field dropdowns keyed by GType name: `Country`, `Group`, `SentBy`, `Purpose`, `SentTo` (plus `Date`). Each dropdown's model holds items whose `.id` is the field code (and an `'Any'` / `'None'` sentinel). Select a value by matching `.id` then `dropdown.set_selected(pos)`; this fires `notify::selected-item` and refilters automatically.

```python
# Filter Documents to one sender, then bring the page forward.
workspace = app.get_widget('workspace')
workspace.clear_filters()
dd = (app.get_widget('ws-dropdowns') or {}).get('SentBy')
model = dd.get_model()
for i in range(model.get_n_items()):
    if model.get_item(i).id == 'BANKNAME':
        dd.set_selected(i)            # triggers refilter
        break
workspace.show_stack_page('workspace-default')
```

### Iterating documents in code

- `workspace.view.store` → `Gio.ListStore` of all `MiAZItem`s (unfiltered).
- `workspace.view.filter_model` → only what is currently visible.
- `MiAZItem` fields: `id` (filename), `date`, `country`, `group`, `sentby_id`, `purpose`, `subtitle` (the Concept field), `sentto_id`, the `*_dsc` human-readable descriptions, `active` (valid per config), `extension`.
- Map a field code to its display name with `app.get_config('SentBy').load_used()` → `{code: description}` (same for `Country`, `Group`, `Purpose`, `SentTo`).
- Or, outside the view: `util.get_fields(filename)` → `[date, country, group, sentby, purpose, concept, sentto]`; gate on `util.filename_is_normalized(stem)`.

**Plugin helper on MiAZPlugin:**
```python
self.plugin.add_workspace_page(my_widget, 'my-view', _('My View'), 'my-icon')
```

**Workspace page lifecycle: the plugin system owns the page.**

PluginSystem creates a fresh plugin instance per activation, so a plugin cannot remember what it added last time. It does not need to. `add_workspace_page` records the page against the plugin, and `unload_plugin` removes it, next to where it already removes that plugin's web content and rename-dialog tabs.

So a page-adding plugin builds a page in `startup()` and does nothing about it in `do_deactivate()`:

```python
def startup(self, *args):
    self._page = MyView(self.app)
    self.plugin.add_workspace_page(self._page, 'my-view', _('My View'), 'my-icon')

def do_deactivate(self):
    self._page = None          # the plugin system removes the page itself
```

Earlier versions required the plugin to hide the page on deactivate and find it by name on the way back, to dodge a "duplicate child name in AdwViewStack" warning. That is gone: `remove_stack_page` now removes the child instead of hiding it, so the name is free and adding a fresh page just works. Guard any late-firing handler with `if self._page is not None`.

This is a helper, not a restriction. `workspace.get_stack()` still returns the real `Adw.ViewStack`, and a plugin that wants to manage its own pages there can.

**Contributing to the sidebar and the header bar** works the same way. The plugin system detaches whatever these hand it, so `do_deactivate` has nothing to undo:

```python
# A row in the sidebar's plugin section.
self.plugin.add_sidebar_widget(row, widget_key=MY_ROW_ID)

# A button in the header bar; position is 'left' or 'right'.
self.plugin.add_headerbar_widget(button, position='left', widget_key=MY_BUTTON_ID)

# A filter dropdown, wired the way the built-in ones are: sized, joined to the
# shared size group, appended to the 'plugin-dropdowns' list the workspace
# filter pass reads, registered under 'plugin-<Name>-dropdown', and shown
# behind the plugin's icon.
self.plugin.add_sidebar_dropdown(dropdown)
```

Pass `widget_key` whenever the plugin looks the widget up later. The key is unregistered on unload along with the widget: detaching a widget but leaving its key is a trap, because the next activation finds the old widget, concludes it has nothing to do, and never re-attaches anything. The retired `MiAZFullscreen` had exactly that bug, and its button did not come back after a disable/enable cycle.

Reaching `sidebar-plugin-section`, `headerbar-left-box` and friends directly still works. These only save writing the teardown.

**Menu entries are recorded, not rebuilt by rerunning startup.** `install_menu_entries(callbacks)` builds the declared entries and appends each one, remembering it against the plugin; `install_menu_entry(menuitem, category=None, subcategory=None, name=None)` is the single item underneath it. `install_menu_submenu(title, menu)` does the same for a plugin whose actions belong one level deeper than its own entry. No bundled plugin uses it any more: MiAZPeriodicity did, and declares three MenuEntries instead now. The workspace menu is thrown away and rebuilt whenever plugins change, and the rebuild replays those records.

It did not always. The rebuild used to clear every loaded plugin's `started` flag and call its `startup()` again, so each plugin ran its whole setup once per load or unload of **any** plugin: another gesture on the column view, another background probe of the scanner, another handler. One of those extra gestures is what made a right click crash after the plugin was disabled. Two rules follow:

- **Never append to a shared menu directly.** `app.install_plugin_menu(...)` followed by `append_item` leaves the entry unrecorded, and the next rebuild drops it. That is what happened to the notes backup and restore entries. Pass the category and subcategory to `install_menu_entry` instead.
- **`startup()` runs once per activation.** Guarding its expensive half with a sentinel widget is no longer needed, though it does no harm.

**Contributions are refused once the plugin is unloaded.** `MiAZPlugin.is_active()` goes false before `do_deactivate` runs, and every contribution helper (menu entry, submenu, workspace page, sidebar widget, header bar widget, sidebar dropdown, document tab) returns early when it is false. Background work that finishes late cannot add UI for a plugin that is gone: `MiAZAutoScan` builds its source menu when the scanner answers, which can easily be after the user disabled it.

**A plugin that stores data per document follows renames it did not hear.** `MiAZRepository` writes every rename into `<repo>/.conf/renames.json` (`backend/renames.py`, `RenameJournal`, the newest 5000), whichever frontend made it. `self.plugin.follow_renames(callback)` replays the ones made since the plugin last looked, as `callback(old_name, new_name)`, and saves the position now and on unload; the first call ever replays nothing. Call it in `startup()` before anything that drops data for missing documents (MiAZPeriodicity calls it before assigning defaults). Handlers must be idempotent: after a crash the renames heard live are replayed once more.

**A plugin may say which plugins it needs.** `Dependencies` is a comma separated list of
plugin `Name` values, written in both `plugin_info` and the `.plugin` file like every
other key:

```python
'Dependencies':  'MiAZPeriodicity, MiAZOikos',
```

Enabling a plugin whose dependencies are installed but disabled asks first and then
enables the chain, dependencies before dependants. A dependency that is not installed is
named and the enable is refused. Disabling a plugin another enabled plugin needs is
refused and the dependants are named. The resolution itself is four pure functions in
`services/pluginsystem.py` (`parse_dependencies`, `resolve_required_chain`,
`chain_contains`, `find_dependents`), covered by `tests/test_pluginsystem.py`. No bundled
plugin declares dependencies today; the key exists for out-of-tree plugins.

**A plugin that registers a service must take it away.** `app.set_service(name, None)` removes it, and `set_service` replaces rather than ignoring, which it used to do. In `do_deactivate`, disconnect the signals the service took and then remove it. The old projects plugin once left its own registered: it kept reacting to every file change and writing to the repository the user had switched away from. No bundled plugin registers one today.

**Verifying it**: `tests/ui/test_ui_plugin_cycle.py` loads, unloads and reloads every plugin twice and compares pages, menu entries, sidebar and header bar contents and rename tabs. `tests/ui/test_ui_plugin_signals.py` counts the handlers on every long-lived emitter around a cycle, which is the only way to see a handler that was never disconnected. `PYTHONPATH=. python scripts/devel/check_plugin_ui.py [PluginName ...]` remains for looking at one plugin by hand.

### Startup flow

1. `MiAZ.miaz.py:MiAZ.run()` → creates `MiAZApp(Adw.Application)` → `app.set_env(ENV)`
2. `app._on_activate()` → creates `MiAZPluginSystem` → `_setup_ui()` → `workflow.switch_start()`
3. `switch_start()` → `repository.load()` → `app.load_plugins()` → `switch_finish()`
4. `switch_finish()` → creates `MiAZWatcher`, sets up workspace page

### Switching repository

`MiAZWorkflow.switch_start(repo_id=None)` is the one way in, at startup and for every later switch. **It never restarts the application.** In order:

1. An unknown `repo_id` is rejected before anything is torn down, and the repository on screen is left alone (returns `False`).
2. `repository-switch-started` is emitted, then every loaded plugin is unloaded (`pluginsystem.unload_all()`) and `app.set_plugins_loaded(False)`. The enabled set is per repository (`plugins-used.json` lives in the repository `.conf`), so the plugins of the one being left have to go before the new list is read.
3. The target is resolved: `repository.use(repo_id=...)` for a named one, `repository.reset()` for the default. `use()` does **not** write `App.current`, so a switch and a change of default are two separate decisions.
4. `repository.load()` disposes the previous `MiAZConfigStore` and publishes the new configurations, then emits `repository-switched` → `switch_finish()` (re-points the watcher with `set_path()`, shows the workspace page, emits `repository-switch-finished`).
5. `MiAZRepoSettings` is rebuilt, `app.load_plugins()` loads what the new repository enables, and `application-started` is emitted, which is where `MiAZWorkspace._on_finish_configuration` reloads the view and reconnects to the new configuration objects.

Two rules follow from that order:

- **Anything naming the repository to the user calls `repository.get_active_id()`**, not `App.current`. They differ whenever a switch did not set the default, and `current` then names a repository that is not on screen.
- **Reload work belongs after the configurations are swapped**, so listen to `repository-switch-finished` or `application-started`. `repository-switch-started` fires before the swap and means "teardown is beginning"; a handler that repopulates there binds to the objects being replaced.

A scan already in flight when a switch happens is discarded on arrival: `_apply_parse_results` compares `_repo_docs` with the current `repository.docs` and drops what belongs to the repository that was left.

## Embedded web (webserver + Browser page)

MiAZ ships a **minimal static-file HTTP server** and a built-in WebKit page so plugins can publish browsable HTML (reports, dashboards, summaries) without bundling a server each.

> **Note:** there is no request-routing, action bridge (`miaz.invoke`), per-run token, or `run_on_main_loop` in the webserver. Earlier revisions of this file documented such an API; it does not exist in the code. `webserver.py` is ~130 lines of static serving only.

### Webserver service (`MiAZ/backend/webserver.py`)

`MiAZWebServer` is registered as `app.get_service('webserver')` and started during `_on_activate`. It is a `ThreadingHTTPServer` wrapping a `SimpleHTTPRequestHandler` rooted at the WWW dir, running on a daemon thread (never blocks the GTK main loop), bound to a free localhost port (`port=0`).

| Method | Returns |
|---|---|
| `get_root()` | served directory (`ENV['LPATH']['WWW']`) |
| `get_host()` | bound host (`127.0.0.1`) or `None` |
| `get_port()` | OS-assigned port or `None` |
| `get_url()` | `http://<host>:<port>/` or `None` |
| `is_running()` | `bool` |
| `start()` / `stop()` | idempotent lifecycle |

### WWW root and publishing convention

The serving root is `ENV['LPATH']['WWW']` = `~/.MiAZ/var/www/html`. A plugin publishes a site by writing files to `<WWW>/<PluginName>/`, with an `index.html` at its top. The directory name is the page key; the matching plugin `Description` becomes its dropdown label. To make the Browser refresh, rewrite the page **directory** (the WWW monitor watches created/deleted/moved entries, not in-place edits): the `MiAZInsights` plugin `rmtree`s and recreates its dir on every republish for exactly this reason.

### Built-in Browser page (`MiAZBrowserPage`, `widgets/browserpage.py`)

A WebKit 6.0 viewer added to the **workspace** stack as `'workspace-browser'` (also `app.get_widget('workspace-browser')`). Header bar with Back, a page dropdown, and Refresh. It scans `<WWW>/*/index.html`, lists each as a dropdown entry (followed by the user help, see "User help"), and loads it via the webserver URL when running, else a `file://` URI. It watches the WWW root with `Gio.FileMonitor` (`WATCH_MOVES`, 500 ms debounce) and refreshes the dropdown when plugin dirs appear/disappear. The context menu is replaced with just **Copy** / **Select All**, and **Ctrl+C** copies the selection (read-only viewer).

**Showing a plugin's page.** `browser.show_page(key)` (`app.get_widget('workspace-browser')`) selects the page published under `<WWW>/<key>/`. A key not published yet is remembered and selected when the page appears, so a plugin may ask before its first build is written. Call it after `workspace.show_stack_page('workspace-browser')`; `MiAZInsights` does both for its **Open insights** entry.

**Opening repository documents from a page.** A served page links a document with the `miazdoc:<filename>` URI scheme. The page's `decide-policy` handler intercepts only `LINK_CLICKED` navigations whose URI starts with `miazdoc:`, cancels the navigation, and opens the named repo document via `actions.document_display(name)` (system handler). Every other link navigates normally. There is no custom URI scheme registration, no in-process file streaming, and no `load_path()` API. Caveat: WebKitGTK has no built-in PDF viewer; render HTML/SVG/images/text in the page and open PDFs via the system viewer.

Vendor third-party JS inside the plugin to keep resources local; fall back to a CDN only when the local copy is missing.

## UI subsystems and gotchas

### Dialogs (`services/dialogs.py`)

- **Where a dialog opens: `app.get_dialog_parent(widget=None)`.** Never present a dialog or a `Gtk.FileDialog` over `app.get_widget('window')`: when Repository settings, the rename window, Repository health or the notes list is in front, the dialog opens in the main window behind it. `get_dialog_parent(widget)` returns the widget's own window when it is shown; without a widget, the active window, then the one focused last, then the main window. Only `Adw.Window` / `Adw.ApplicationWindow` qualify, since they are what can host an `Adw.Dialog`. `show_info`, `show_error` and `show_warning` already run their `parent` through it. Pass the clicked widget when there is one. Covered by `tests/ui/test_ui_dialog_parent.py`.
- `MiAZDialog` (`app.get_service('dialogs')`): factory of `Adw.AlertDialog`s (`show_info`, `show_error`, `show_question`, `show_confirmation`, `show_toast`). `Adw.AlertDialog` renders as an in-window overlay; it cannot be dragged.
- `MiAZFormDialog(Adw.Dialog)`: what `show_action` and `show_noop` return. A form or a view, with title and actions in an `Adw.HeaderBar` (Cancel left, neutral; Apply right, suggested; a view keeps the header bar close button). It mirrors the `Adw.AlertDialog` API the callers use (`add_response`, `set_response_appearance/enabled`, `set_default_response`, `set_close_response`, `response` signal) and emits `response` with the close response on every dismissal, which `tests/ui/test_ui_dialog_leaks.py` relies on. `add_header_widget(widget, start=True)` adds a tool to the header bar. Messages stay `Adw.AlertDialog`, with neutral text: no dialog is tinted, and only `show_confirmation` has a red button.
- `MiAZWindowDialog(Adw.Window)`: a **movable, top-level** dialog for when the overlay is not wanted (used by the rename flow). It mirrors the slice of the AlertDialog API callers use (`add_response`, `set_response_appearance/enabled`, `set_default_response`, `set_close_response`, `response` + `closed` signals).
  - **Gotcha:** do **not** pair `set_transient_for` with `set_modal(True)`. GNOME's `org.gnome.mutter attach-modal-dialogs` (default `true`) then glues the window to the parent titlebar so it moves with the parent. To keep it free-floating *and* block the parent, set it transient (not modal) and disable the parent with `window.set_sensitive(False)`, re-enabling on the dialog's `closed` signal. This is how `MiAZActions._document_rename_single` does it.
- `MiAZDialogAdd(Adw.Dialog)` / `MiAZDialogAddRepo`: HIG key+description input dialogs, emit `response`.

### Rename flow (`services/actions.py`)

`document_rename` → `_document_rename_single(doc)` builds the `MiAZRenameDialog` content (`widgets/rename.py`) inside a `MiAZWindowDialog` with responses Cancel / Preview / Rename. Registered as widget `'dialog-rename'` and announced via the `rename-dialog-built` signal. Unlike an AlertDialog it does not auto-dismiss on a response: the handlers close it explicitly on Cancel or a successful rename. There is no confirmation question any more: Rename applies at once and the toast offers **Undo** (`actions.undo_rename(source, target)`, which refuses when the old name is taken or the document has moved again). **Fill from document** (`rename-button-fill`) runs `detect_all()` from a button beside the Suggest menu. `MiAZAutoScan` chains multi-page scans by connecting the dialog's `closed` signal.

Each vocabulary field (Country, Group, SentBy, Purpose, SentTo) has a manage button beside its list (`MiAZRenameDialog.MANAGERS`, widget `rename-manage-<Type>`), calling `actions.manage_resource` with the matching `configview` class. It is the way to enable a value that exists but is not enabled for that field, such as a sender used as a recipient; the list refills through the config's `used-updated` signal. "New …" at the top of each list adds a new value.

### Date detection (`util.filename_guess_date`, `util.dates_from_text`)

`dates_from_text` reads every **unambiguous** date out of a piece of text and returns it as `YYYYMMDD`, in order of appearance. It accepts a year-first date with a separator (`2024_03_15`, `2024-03-15`, `2024.03.15`), a solid eight-digit run even inside a longer one (`IMG20240315123456`), and a year-last date whose order is decided by the text itself (`15_03_2024`, because there is no month 15). It refuses what it would have to guess: `03_04_2024` is 3 April or 4 March depending on the country, so it reads nothing. Two-digit years are refused for the same reason. Years outside 1900..2100 are rejected, which is what keeps an ID or an IBAN from being read as a date.

`dates_from_metadata(filepath)` reads the date the file itself carries, and needs **no third-party library**. For a PDF it scans the raw bytes for `/CreationDate (D:YYYYMMDD…)` and `<xmp:CreateDate>`; only when the plain scan comes back empty does it inflate up to `_PDF_MAX_STREAMS` Flate streams and look again, which is where an XMP-only PDF keeps its packet. For an image it walks the EXIF TIFF block by hand (`_exif_original_date`, tags `0x8769` → `0x9003`) and also scans for an XMP packet. A file starting with the ZIP magic is read as an office document: `docProps/core.xml` `dcterms:created` for OOXML, `meta.xml` `meta:creation-date` for OpenDocument, matched by magic number rather than by listing a dozen mime types. `/ModDate` is deliberately not read, and when several creation dates are present (an incrementally updated PDF carries one Info dictionary per revision) the earliest wins.

Metadata is a claim by whatever wrote the file, not ground truth. An office document made from a template inherits the template's created date, which in this repository is off by years for two files. It is still a date about the document rather than about when it was downloaded, and the rename preview shows it before anything is applied.

This used to go through `pypdf` and `Pillow` behind `except ImportError: return ''`. Neither is a dependency of MiAZ, so on a normal install the whole branch was dead and the date silently fell through to the mtime. Do not reintroduce that shape: an optional import whose failure path is indistinguishable from "no date found" is a feature that is off without saying so.

`filename_guess_date(filepath, concept_hint)` chains: `dates_from_metadata` first, then the first unambiguous date in the concept hint (where `filename_normalize` keeps the original filename), then `UNKNOWN_DATE` (`99991231`, in `backend/util.py`).

**Metadata wins over the name, and the order matters.** A filename is not a reliable place to find a date: invoice numbers, policy numbers and national IDs are digit runs that pass every shape check a date parser can apply. `RG240719880042` is an invoice number, and `15111990` inside it reads as a perfectly valid 15 November 1990; `1988073100123` is a national ID that reads as 27 January 1979. Metadata cannot fail that way, because a field named `CreationDate` holds a date or holds nothing. Measured against 1257 hand-filed documents, the metadata date agreed with the owner's choice 46% of the time and the filename date 26%, and where both existed and disagreed the metadata was right 5 times to 3. End to end the swap moves only 2 documents, because the two sources rarely both fire; it is worth it for the failure mode it removes, not for the aggregate.

`util.filename_get_creation_date` was renamed to `filename_get_modification_date`, since it reads `st_mtime` and the old name claimed something it never delivered. It has no callers; use `dates_from_metadata` for a document date.

There is **no mtime fallback**: a document downloaded today has today's mtime, so the old one filed every dateless document under its import date and looked like "MiAZ always suggests today". `UNKNOWN_DATE` is a real date, so the entry validator, the calendar and the sort order need no special case, and it sorts last so unknown dates group at the end of the workspace.

Measured on a 1257-document repository: 1094 dates from metadata, 19 from the name, 144 unknown, at 1.6 ms per document.

Both rename paths use it. The single rename (`widgets/rename.py`) prefills the date in `set_data` when field 0 is empty; `detect_date()` reads it again on demand from the *current* concept entry text, so it also works for a document already filed under a wrong date. It is wired to the "Date" item under "From this document" in the rename dialog's **Suggest** menu (`services/actions.py::build_suggest_menu`); see the field-detection section below for the rest of that menu. The mass rename Date dialog reads per file when its checkbox is ticked and reports how many dates it really read.

### Local field detection (no AI)

`backend/extract.py` is the core, non-AI counterpart to the `MiAZAIAssistant` plugin's LLM-based suggestions: same idea (read the document, propose filename fields), no network call and no API key. It has no GTK imports, matching every other `backend/` module.

`extract(path) -> ExtractResult(text, method)` gets a document's text: `pdftotext` for a PDF with a text layer, falling back to `pdftoppm` + `tesseract` OCR when there is none; `tesseract` directly for an image; the file's own bytes for plain text/Markdown. `ExtractResult.is_useful` gates on a minimum length and at least one letter, the same bar `MiAZAIAssistant` used before this module existed (it now delegates to it — `miazai/extractor.py` calls `MiAZ.backend.extract.extract()` for every format except `.docx`, which stays plugin-only since `python-docx` is not a core dependency). `match_vocab(text, used)` returns the key of a repository's used vocabulary (`MiAZConfig.load_used()`, key → description) whose description occurs in `text`, longest description first so a specific match does not lose to a shorter coincidental one.

`pdftotext`/`pdftoppm` (poppler-utils) and `tesseract` are **hard package dependencies** (`miaz.spec` `Requires`, `debian/control` `Depends`), not optional like `MiAZOCR`'s `ocrmypdf`. `missing_tools()` still checks for them at call time, because a dev install can be missing them regardless of what the packages declare (the AppImage carries its own copies, see below); `widgets/rename.py::_notify_missing_tools` shows the same install-command dialog shape as `MiAZOCR`'s.

`widgets/rename.py` exposes `detect_country()`, `detect_sentby()`, `detect_sentto()` (one `extract()` + `match_vocab()` pass each, backgrounded through `run_in_background`) and `detect_all()` (one extraction, every field applied together). Group, Purpose and Concept are deliberately not guessed: they are open vocabulary, where a wrong guess is harder to notice than a missing one, unlike Country/SentBy/SentTo which only ever resolve to something already in the repository's used list. `services/actions.py::build_suggest_menu()` registers the five `rename-detect-*` actions in the "From this document" section of the shared Suggest `Gio.Menu` (`rename-suggest-menu`), built once and cached the same way `MiAZMassRename.build_menu()` is: each callback resolves the *current* rename widget (`app.get_widget('rename-widget')`) rather than closing over one, since the menu outlives any single dialog. The commonest of them, every field at once, is also the **Fill from document** button (`rename-button-fill`) in the dialog's header.

### Plugin index

`scan_plugin_index()` reads both plugin directories and writes `index-plugins.json`. `update_available_plugins()` writes the scanned set into the open repository's available plugins. They are separate because only the second one needs a repository: the constructor scans once, `repository-switched` updates only, and `create_plugin_index()` still does both for the one caller that really changed what is on disk (importing a plugin ZIP). Do not put them back together; that is what made the constructor scan, fail on the repository half, warn, and then have the first switch redo the whole thing.

### Archive extraction

`util.check_zip_members(names, install_dir)` is the one place that decides whether an archive may be unpacked. It raises `RuntimeError` for any member that would land outside `install_dir`. It is a **module-level** function, not a method, so callers without the app object can reach it: `backend/notes.py` builds its own `ZipFile` and has no service registry.

Three callers, and there must not be a fourth that skips it: `util.unzip` (which every `util.unzip` caller inherits), the plugin ZIP import in `MiAZPlugins._on_item_available_add_response` (which goes through `util.unzip`, **not** `extractall`), and the notes restore.

Note what this check is and is not. CPython's `zipfile` already strips `..` and leading separators, so a member named `../evil` is quietly rewritten to sit inside the target rather than escaping: nothing gets out today. The check exists so that case is refused out loud instead of silently relocating a file, and so the guard is already in place if extraction ever moves to `tarfile`, which sanitises nothing. Do not describe it as fixing a live traversal escape.

### First-run repository assistant (`widgets/assistant.py`)

`MiAZRepoAssistant(Adw.Window)` is a guided wizard shown when **no repository is configured** (triggered from `MiAZWorkflow._maybe_launch_assistant`; also reachable via `actions.show_repository_assistant`). Pages: welcome, create-repository (free-text name → derived key via `util.valid_key`, location), Countries (the config selector), and a summary. Countries is the only field it asks about: `MiAZRepository.init` writes `groups-used.json`, `purposes-used.json`, `senders-used.json` and `recipients-used.json` from the shipped defaults (`MiAZRepository.DEFAULT_VALUES`), so a new repository can file a document immediately, while the country list is the whole ISO set and nobody wants all of it. The summary still reports the enabled count for all five fields (`SUMMARY_PROPERTIES`). It initialises the repo before building the selector pages and runs the normal workspace load through `MiAZWorkflow.switch_start` on finish.

### Repository settings window (`widgets/settings.py`, `widgets/settingsnav.py`)

`MiAZRepoSettings` is one `MiAZSettingsNavigator` (`repository-settings-nav`): a single list on the left and the chosen page on the right. The rows are **General**, then **Vocabulary** (Countries … Recipients, then plugin vocabularies), then **Plugins** (**Turn plugins on and off**, then one page per settings category: Documents, Interface, Other plugins). The title is the repository's name, with "Repository settings" as subtitle.

The pages still belong to the widgets that build them: `MiAZMetadataPage` and `MiAZRepoSettingsPage` are `MiAZSidebarStack`s whose own lists are hidden (`set_sidebar_visible(False)`). The navigator follows them through `connect_pages_changed` (a plugin adding a vocabulary or a settings page gets a row) and `connect_page_shown` (a caller asking a section for a page directly, as "Manage periodicity" does, moves the list too). The window's `layout()` decides the row order, independent of which widget owns a page. **Turn plugins on and off** is `MiAZPluginList` (`widgets/pluginlist.py`, widget `repository-settings-plugin-list`): one `Adw.ActionRow` per plugin, grouped by category (`plugin_rows`), with the description as title, "Subcategory · Name" as subtitle, the plugin icon, a switch, a **Settings** button when the plugin is on and has a settings builder, and a Help button from its `Help=` id. It replaced the two-list `MiAZPlugins` selector in this window. The rules for turning a plugin on or off (dependencies, refused activation, the ZIP install) live in `MiAZPluginToggle` (`widgets/configview.py`), which both use. The navigator also answers `get_n_pages`, `get_nth_page`, `set_current_page` and `get_current_page` with one "page" per section (0 vocabulary, 1 plugins, 2 settings), and is registered under the old `repository-settings-notebook` key as well, so `show_repository_settings(page=...)` keeps working.

### Selection bar (`widgets/workspace.py`, `widgets/mainwindow.py`)

A `Gtk.ActionBar` captioned **Actions** (`workspace-selection-bar`), under the views toolbar and above the documents, always shown: it holds every document action. The two bars sit on top together since 0.5-fixes; each starts with a dim caption (`_bar_caption`: "Show" for the views toolbar, "Actions" here, and "Filtered by" on the filter-tags revealer above both, outside its flowbox since that is rebuilt per filter change), hidden narrow by `set_view_labels`, and a separator closes the actions bar off from the list. Left (`workspace-selection-start`): **Add** (`headerbar-button-add`, always visible), then **Clear** (`workspace-selection-clear`) and the count (`workspace-selection-label`), both only with a selection. Middle (`workspace-selection-center`): **Open** (`headerbar-button-view`), **Preview** (`headerbar-button-preview`, a labelled toggle, closed and hidden when the selection empties), **Rename…** (`headerbar-button-rename`, or `headerbar-button-massrename` for two or more), **Copy names** (`selection-button-copy-names`), `headerbar-right-box` (where plugins and the notes indicator add buttons, so the key name is historical), **More** (`selection-button-more`, the right-click menu model, re-pointed on every plugin rebuild) and, narrow, the one-menu fallback `headerbar-button-actions`. Narrow, the bar keeps only Add, the count and Move to Trash (it must measure 360 px or less): Clear, Preview, Open/Rename…, Copy names, More and `headerbar-right-box` are hidden, and the fallback menu gains Preview and Copy names. The preview header (`MiAZDocPreview.header`) folds zoom into `menu_zoom` through `set_narrow`. Right (`workspace-selection-end`): **Move to Trash** (`headerbar-button-delete`), the only red button, kept visible even when narrow. The views toolbar ("Show") only says what is on screen: the view toggles (icon and label for built-in and plugin views alike, `_make_view_button`; icon only when narrow via `workspace.set_view_labels`, or when their labels do not fit: see `MiAZFitBin`), the amber Review toggle (`miaz-review` class, "N to review") and the view's own controls, plus `workspace-shown-list`, where the "Showing: …" tag of an explicit list (`show_documents`) sits, since it has no sidebar control. The "Filtered by" revealer is revealed only while a filter is on **and** the sidebar is hidden (`main-split-view` `show-sidebar`); with the sidebar open, `_highlight_sidebar_filters` paints each active control instead, through `palette.set_filter_highlight(widget, key)` and the `miaz-filter-<key>` classes (`FILTER_COLOURS`: the field colours plus `Other` for the searches and plugin dropdowns; the date counts unless it is on All documents). The widgets are built with the header bar and moved in by `_move_document_actions_to_toolbar`, because the workspace does not exist yet when the header bar is built. How each bar labels its buttons (icons and text, icons only, text only) is a setting per bar, App config `toolbar-style-show` / `toolbar-style-actions`, read and applied through `widgets/barstyle.py` (`style_button`); `mainwindow.apply_bar_styles()` restyles both after a change, and narrow still forces the views and Add to icons. Each bar sits in a `MiAZFitBin` (`widgets/fitbin.py`; `workspace-toolbar-fit`, `workspace-selection-bar-fit`), an `Adw.BreakpointBin` that measures what the bar needs with its text and goes `compact` when there is less: the buttons then show icons, Move to Trash keeps its text. Code that changes what a bar holds calls `queue_fit()` on it.

### Header bar "Add" menu (`widgets/mainwindow.py`)

An `Adw.SplitButton` (`headerbar-button-add`): its main part opens the file chooser (`importdoc.import_files`), its arrow a persistent `Gio.Menu` (`headerbar-add-menu`) that aggregates the core `importdoc` action plus every **Import**-subcategory plugin action, so documents can be added even when filters leave the workspace empty (the "No documents found" page has no context menu). Built in `_populate_add_menu`, which always appends the core service's `importdoc.menuitem` first, then reuses each loaded Import plugin's `plugin-menuitem-<name>` item; visibility kept in sync by `_update_add_button_visibility` (always visible now that a core entry always exists); rebuilt on `plugins-updated`.

### Icons

Every icon MiAZ asks for by name is symbolic: its name ends in `-symbolic`,
so GTK draws it in the text colour and it follows the light or dark theme.
MiAZ draws its own (`data/resources/icons/hicolor/scalable/io.github.t00m.MiAZ-*-symbolic.svg`,
16 px, one fill colour) rather than relying on the desktop's icon theme, which
differs between GNOME, KDE and the rest. The only multi-colour icons are the
application icon and its logo. `backend/icons.py` holds the names and
`is_single_colour(svg_text)`, the rule that tells a drawing that can be
symbolic from one that cannot. `tests/test_icons.py` enforces all of it: it
scans `MiAZ/frontend/` and `data/resources/plugins/` for icon names and fails
on a name that is not symbolic, not installed, or a bundled plugin icon that
is not single colour. The application icon is allowed only where it is brand
artwork (the window icon, the welcome page, the first-run assistant), and each
of those is listed in `COLOUR_ALLOWED` by file, function and icon name. An
exemption by name alone would let any tab or button wear the colour icon,
which is how the Documents tab once did. A listed call that no longer exists
fails the test too, so the list cannot go stale.

**File types.** `filetype_family(extension)` maps an extension to one of eight
families (`pdf`, `image`, `text`, `document`, `spreadsheet`, `presentation`,
`archive`, `generic` for the rest), decided from the extension rather than the
shared MIME database so a document gets the same icon on every distribution.
`filetype_icon(family)` gives its icon name. `icm.get_mimetype_icon_for_extension`
(Type column) and `MiAZFileTypeBadge` (the no-preview card in Grid) both go
through them.

**Sizes and colour** (`widgets/iconstyle.py`). Two App config keys,
`icon-size-list` (16, 24 or 32; the Type column) and `icon-size-card` (32, 48
or 64; the badge), and `filetype-icon-colour` (off by default). An image opts
in with the CSS class `miaz-icon-list` or `miaz-icon-card` and sets no pixel
size of its own; `iconstyle.apply(app)` loads both sizes into one CSS provider
and queues a resize on the sized images on screen, since GTK does not always
re-measure when only `-gtk-icon-size` changes. Each file type image also
carries `miaz-filetype-<family>` (`set_family_class`, which drops the class a
recycled cell had before). The family colours, a light and dark pair each in
`FILETYPE_COLOURS` (`widgets/palette.py`), apply only below the class
`miaz-filetype-colour`, which `apply` puts on the main window when the switch
is on. The three rows are in Preferences, User Interface.

### Crash handling

`MiAZCrashHandler` (`services/crash.py`, the first service installed) sets `sys.excepthook` and `threading.excepthook` to show a GUI crash dialog. `backend/crash.py` provides a console/log-only excepthook (`install_backend_excepthook`) for headless/backend contexts.

The dialog is presented over the window the user is currently using, not always the main window. `_present_target` walks `Gtk.Window.get_toplevels()` and returns the visible, `is_active()` top-level, falling back to the main window when none is active. This keeps the dialog on top when a crash fires while a separate top-level (for example the rename window, `MiAZWindowDialog`) is in front. The "Try to Continue" response is offered only when the main window exists; a crash at startup shows "Close MiAZ" only.

### Mass rename

`MiAZMassRename` (`services/massrename.py`, service `massrename`) sets a single filename field across the whole selection. It was a plugin and is now core. `build_menu` (called once in `__init__`) registers the seven `massrename-*` app actions and stores a shared `Gio.Menu` as the `massrename-menu` widget. Three dialog builders back the menu: `rename_field` (value dropdown for country/group/purpose/sentby/sentto), `rename_date` (calendar, plus a "Detect date from each file" checkbox, on by default, that sets each file's date per file via `util.filename_guess_date` instead of one shared calendar date; a file whose date cannot be read keeps a valid current date rather than getting `UNKNOWN_DATE` (`date_for`), and the dialog reports read, kept and unknown counts), and `rename_concept` (the guided concept transform; the pure ops are module-level functions in the same file, e.g. `parse_positions`, `keep_tokens`, `apply_concept_op`). All three preview with `MiAZColumnViewMassRename` and apply through the shared rename loop (no `MiAZStatus.BUSY` toggling; skip-and-continue; `util.filename_rename` + debounced workspace refresh).

The menu is exposed from two places, both reusing the one stored `massrename-menu` (rebuilding it would re-register the actions and fail):
- The selection bar above the documents (`widgets/mainwindow.py`, placed in `workspace-selection-center`): a `Gtk.MenuButton` (`headerbar-button-massrename`) labelled **Rename…**, like the single-rename button. `_update_selection_widgets` shows the single-rename button when exactly one document is selected and this menu button when two or more are selected.
- The right-click selection menu: `_append_massrename_submenu` adds a "Mass renaming" submenu, called from both `_setup_menu_selection` and `_on_plugins_updated` (which rebuilds the menu).

### Copy document names

`MiAZActions.document_copy_names()` (`services/actions.py`) puts the selected document names on the clipboard, one per line, in the order the workspace shows them. It was the `MiAZCopy2Clipboard` plugin. The text is composed by the module-level `document_names_text(items)` and the method returns it: on Wayland only a focused client may set the clipboard, so reading the value back tests the compositor rather than MiAZ, and the return value is what `tests/test_actions.py` and `tests/ui/test_ui_import.py` assert on. Its `Gio.MenuItem` (`menuitem_copy_names`, action `copy-document-names`, shortcut `<Control><Shift>c`) is built in `__init__` and appended to the workspace selection menu by `mainwindow._append_clipboard_item`, called from both menu paths the way `_append_massrename_submenu` is, so a plugin-driven menu rebuild puts it back.

### Copy, write and open

`actions.copy_text(text)`, `actions.write_email(address)` and `actions.open_uri(uri)` are the shared ways to copy with a toast, start a message in the mail program and open an address. Check a URI that comes from data before opening it (`reach.web_uri` in MiAZContacts lets only web pages through).

### Add documents

`MiAZImportDoc` (`services/importdoc.py`, service `importdoc`) adds documents to the repository from the local filesystem via `Gtk.FileDialog`. It was the `MiAZImportDoc` plugin and is now core, because every repository needs a way to add its first document and that action should not be behind an optional, togglable plugin. `__init__` builds its `Gio.MenuItem` once (`factory.create_menuitem`, action `import-doc`, shortcut `<Control>i`) and stores it as `self.menuitem`; `import_files`/`_on_filechooser_response` resolve the chosen files and hand their paths to `import_paths(paths)`, which does the actual copy (`util.filename_normalize` + `util.filename_import`) and reports successes and failures via toast/error dialog.

`import_directory()` opens a folder chooser and hands the chosen path to `import_dropped()`, so a chosen folder and a dropped one raise the same question about subfolders and answer it once. It has its own menu item (`self.menuitem_dir`, action `import-dir`, shortcut `<Control><Shift>i`), appended to the headerbar Add menu right after the first one. It was the `MiAZAddFromDir` plugin, moved into the core for the same reason `MiAZImportDoc` was: adding documents is not optional.

Every entry point goes through `import_paths`, so a document added by dropping it is the same operation, with the same reporting, as one picked from a chooser. Above `BATCH_THRESHOLD` (20) files it takes the batched route instead (`needs_batch`): the workspace is held back with `suspend_updates()`, the watcher is turned off, and the copy runs through `run_in_background`, so a hundred files cause one refresh rather than a hundred. Both are released from the main loop in `_copy_batch`'s `finally`, which is what stops a failure halfway through leaving the workspace suspended for the session. The batched call returns `None`, since it reports later, from the main loop. The drop entry point is `import_dropped(paths)`: plain files are imported straight away; if a dropped folder holds subfolders it asks first, since how many documents it means depends on whether they count (a folder with none is imported directly: both answers would be the same, `has_subfolders`). The question dialog (`_ask_recursive`) carries an **Include subfolders** `Gtk.CheckButton` (`import-drop-recursive`) and a label (`import-drop-count`) that recounts on every toggle, so the user sees how many files each answer would import before answering. The counting itself is the module-level, side-effect-free `expand_dropped(paths, recursive=False)`: folders are replaced by the files they hold (direct children, or the whole tree when recursive), everything else is kept as it is (including a path that does not exist, which the import then reports as failed rather than dropping silently), symlinked folders are not followed, order is the order dropped and each file appears once. Covered by `tests/test_importdoc.py` (the expansion) and `tests/ui/test_ui_dnd.py` (the drop target, the dialog and both answers).

## Plugin system

### Location
- **System** (bundled): `~/.local/share/MiAZ/resources/plugins/` (19 plugins with `.plugin` metadata)
- **User** (imported): `~/.MiAZ/opt/plugins/`

### Discovery
Uses **libpeas** (`Peas.Engine`) with a direct-import fallback for systems missing the Python loader RPM. Engine is fed both search paths at startup. The plugin index is cached at `~/.MiAZ/var/cache/index-plugins.json`; it is (re)built on startup and on `repository-switched` by globbing `<plugins_dir>/*/*.py` and reading each module's `plugin_info`. Bundled plugins ship via `install_subdir('plugins', …)` in `data/resources/meson.build`, so the whole plugin directory (including any vendored assets such as JS libraries) is copied verbatim to `GPATH['PLUGINS']`.

### Plugin contract

A plugin consists of two required files:

```
MiAZPluginName/
├── plugin_name.plugin           ← Peas metadata (INI)
└── plugin_name.py               ← Python implementation
```

**`.plugin` file:**
```ini
[Plugin]
Module=plugin_name
Name=MiAZPluginName
Loader=python
Description=One line description
Authors=Tomás Vírseda <tomasvirseda@gmail.com>
Copyright=Copyright © 2026 Tomás Vírseda
Website=http://github.com/t00m/MiAZ
Version=0.1
Category=Documents
Subcategory=Import
MenuEntry-import=Import documents from ZIP
MenuEntry-doc=Create a new note|<Ctrl>N
```

Valid categories (with subcategories), defined once in `plugin_categories`
(`backend/plugins.py`, imported by `services/pluginsystem.py`):

- `Documents`: Import, Export, Annotation, Contacts, Periodicity, Projects, Search, Assistants
- `Repository`: Health, History, Stats
- `Interface`: Behavior, Display, Accessibility
- `Help`: Examples

Names are one word on purpose: they are labels. The workspace plugins section shows
one submenu per **subcategory** (since the 2026 UI redesign; it used to nest them
under the category), so a plugin's actions read as `Annotation > Create a new note`.
The category still groups plugins in Repository settings. Notes are a section of
their own at the top of the selection menu (`mainwindow._prepend_notes_section`),
and the menu no longer carries a repository item: that is the header bar's
`headerbar-button-repository`.

Write the pair in English in both the `.plugin` file and `plugin_info`. It is a
vocabulary key, translated once at display time by `_(category)` in `configview.py`
and `_(subcategory)` in `app.install_plugin_menu`. Those lookups only resolve because
`plugin_categories` marks every name with `N_()` for extraction into `po/`, so a name
that is not in that dict shows up untranslated. `MiAZPlugin.register()` warns when a
plugin declares a pair the dict does not define; `install_menu_entry(category=...,
subcategory=...)` warns for a pair passed explicitly.

**Python file contract:**
```python
plugin_info = {
    'Module': 'module_name', 'Name': 'PluginName', 'Loader': 'Python3',
    'Description': '...', 'Authors': '...', 'Copyright': '...',
    'Website': '...', 'Help': '...', 'Version': '...',
    'Category': '...', 'Subcategory': '...',
    'MenuEntries': [
        ('doc', _('Create a new note'), ['<Ctrl>N']),
        ('all', _('See all notes…')),
    ],
    'Dependencies': 'MiAZOtherPlugin, MiAZAnotherPlugin'   # optional
}

class MyPlugin(MiAZExtension):
    __gtype_name__ = 'MyPlugin'
    plugin = None

    def do_activate(self):
        self.app = self.object.app
        self.plugin = MiAZPlugin(self.app)
        self.plugin.register(self, plugin_info)
        self.log = self.plugin.get_logger()
        self.util = self.app.get_service('util')
        self.repository = self.app.get_service('repo')
        self.srvdlg = self.app.get_service('dialogs')
        self.factory = self.app.get_service('factory')
        self.workspace = self.app.get_widget('workspace')
        if self.workspace.is_loaded():
            self.startup()
        else:
            self._startup_handler = self.workspace.connect('workspace-loaded', self.startup)

    def do_deactivate(self):
        if hasattr(self, '_startup_handler'):
            self.workspace.disconnect(self._startup_handler)
        self.plugin.set_started(False)

    def startup(self, *args):
        if not self.plugin.started():
            self.plugin.install_menu_entries({
                'doc': self._on_new_doc_note,
                'all': self._on_open_all_notes,
            })
            self.plugin.set_started(True)
```

**Menu entries are declared, not built.** `MenuEntries` says which entries the
plugin has, in what order, under what label and on what shortcut;
`install_menu_entries` says what each one does, keyed by the id the definition
gave it. The plugin never names an action, writes a label or passes a shortcut in
code. Labels go through `_()` in `plugin_info` so they reach `po/`; the `.plugin`
file carries the same entries untranslated, one `MenuEntry-<id>=` key each, because
repeated keys are not an INI file. `tests/test_plugin_menu_entries.py` checks the
two halves agree and that every declared id is wired to a callback.

An entry the definition cannot describe still goes through `install_menu_entry`:
`MiAZAutoScan` builds a submenu of whatever sources the scanner reports, and asks
`get_menu_entry_label('scan')` for its label so even that one is written in the
definition.

**`MiAZPlugin` helper key methods:**
- `register(plugin_obj, info_dict)`,  stores widget reference, creates `conf/` and `data/` dirs
- `get_config_dir()` → `<repo>/.conf/plugins/<Name>/conf/`
- `get_data_dir()` → `<repo>/.conf/plugins/<Name>/data/`
- `get_config_key(key)` / `set_config_key(key, value)`,  JSON config persistence
- `install_menu_entries({id: callback})` → `{id: Gio.MenuItem}`, builds and installs every entry the definition declares
- `get_menu_entries()` → `[(id, label, shortcuts)]` as declared
- `get_menu_entry_label(id)` → the declared label, for an item the plugin has to build itself
- `get_menu_item_name(id=None)` → the action name of one entry, which is also its widget key
- `install_menu_entry(menuitem, category=None, subcategory=None, name=None)`,  appends one item to the workspace menu under category/subcategory
- `get_menu_item(callback)` → `Gio.MenuItem`, the older single-entry path, kept for out of tree plugins
- `create_menuitem(name, label, callback, data=None, shortcuts=None)` → `Gio.MenuItem`, the same arguments as `factory.create_menuitem` plus the bookkeeping; a plugin building its own `Gio.MenuItem` must go through this, not `factory.create_menuitem`, because this is what records the action and its accelerator for teardown
- `install_settings_group(builder)` → `bool`, offers a settings group to the Repository settings window, on the page of the plugin's category (Repository goes to General); `builder` is called with no arguments, returns an `Adw.PreferencesGroup`, and is held rather than called immediately: the window lists one row per category from the registry without calling any builder, and `MiAZRepoSettingsPage.build_category` runs a category's builders the first time its row is chosen, so a slow builder (AutoScan asking SANE what devices exist) is not paid for until that page is shown
- `install_metadata_view(name, title, icon_name, factory)` → `bool`, adds one repository vocabulary under Vocabulary in the Repository settings window, for a plugin that owns a vocabulary rather than a preference (MiAZPeriodicity's periodicities); `factory` is called with no arguments and returns the widget. Unlike a settings builder, it is not held: the window calls every registered factory while the dialog is being built, since the dialog is constructed fresh each time it opens and a vocabulary view is cheap to create
- `show_settings(widget=None)`, the older path: a plugin's own settings dialog, opened directly. MiAZAIAssistant still defines it, for its own standalone dialog reached from outside the Repository Settings dialog. The plugins page no longer has a button for it; `MiAZRepoSettingsPage.build_legacy_rows` is the shim that keeps it working for out-of-tree plugins written against it, with a Configure row under "Other plugins" for any loaded plugin that has `show_settings` but no `install_settings_group` builder
- `add_workspace_page(widget, name, title, icon_name=None)`,  registers a page on the workspace's `Adw.ViewStack`
- `add_workspace_view(widget, name, icon_name, label, control=None)`, adds a view to the Show bar. `control` is `(button, icon_name, label)`: a button at the end of the bar, shown only with that view and labelled the way the bar is set to (MiAZContacts' **Manage contacts…**)
- `add_workspace_column(column, name, title)`, adds a `Gtk.ColumnViewColumn` to the Details table after the built-in columns, with an entry in the column chooser (`workspace.add_column` / `remove_column`, `get_extra_columns()`). The plugin system removes it on unload (`PluginColumnRegistry`). The cells are bound from the row's `MiAZItem`; call `workspace.refresh_rows()` to re-bind after the data behind them changes. MiAZOikos uses it for its Amount column
- `register_document_tab(name, title, factory, icon_name=None, weight=100)` / `unregister_document_tabs()`,  contributes a tab to the single-document rename dialog (see below)
- `get_source_dir()` → the plugin folder, looked up by `Name` then by `Module`
- `get_icon_path()` → `<source_dir>/icon.svg` or `icon.png`, or `None`
- `get_icon_name()` → themed icon name, the plugin's own icon or the generic MiAZ plugin icon; never empty
- `get_logger()` → named logger `Plugin.<Name>`
- `get_name()` → plugin name string
- `get_widget_name()` → `plugin-<Module>` identifier
- `get_plugin_info_dict()` → full plugin info `dict`
- `get_plugin_info_key(key)` → specific info key value
- `menu_item_loaded()` → `bool`, checks if menu item is registered
- `set_started(True/False)` / `started()` → toggle/query started state

### Document tabs (rename dialog)

The single-document rename dialog is an `Adw.ViewStack`. Its first page,
**Fields**, holds the seven filename fields; plugins add further pages through
the `document-tabs` service (`frontend/desktop/services/doctabs.py`). With no
tab registered, the view switcher is not installed and the dialog looks as it
always did.

```python
# in startup()
self.plugin.register_document_tab(
    name='projects', title=_('Projects'),
    factory=lambda app: MiAZProjectTab(app, self.config),
    weight=100)

# in do_deactivate()
self.plugin.unregister_document_tabs()
```

`factory(app)` is called once per dialog and returns a `Gtk.Widget`. Tabs are
ordered by `(weight, title)`; Fields is always first. Registering a name twice
replaces it, and `MiAZPluginSystem.unload_plugin` drops a plugin's tabs even if
it forgets to.

**Icons.** Leave `icon_name` unset and the tab wears the plugin's own icon.
Every plugin has one: ship `icon.svg` next to the module and
`export_plugin_icon()` (`services/pluginsystem.py`) copies it into
`~/.MiAZ/opt/icons` twice, as `miaz-plugin-<module>-symbolic` and as the old
`miaz-plugin-<module>`, which out-of-tree code may still ask for. A plugin
without an icon file gets the generic MiAZ plugin icon.
`MiAZPlugin.get_icon_name()` returns the `-symbolic` name and never an empty
value, so it suits anything taking an icon name. Draw the icon in one colour
on a 16 px grid (see "Icons" below); an `icon.png` or a multi-colour SVG still
loads, keeps its own colours, and gets one DEBUG line saying it is not
symbolic.

The widget answers a duck-typed contract:

| Method | When | Required |
|---|---|---|
| `set_document(doc_id)` | once, when the dialog opens | yes |
| `apply(old_id, new_id)` | after the rename succeeded | yes |
| `is_valid()` | before renaming; `False` vetoes and shows the tab | no |
| `discard()` | on Cancel | no |

`apply` should return `True` when it actually wrote something, so the dialog can
tell an empty apply from a real one (it shows a toast when only tab edits were
saved).

**Hold the edits.** A tab must not write anything while the user edits it. The
dialog calls `apply(old_id, new_id)` only after the rename went through, so
Cancel discards tab edits the same way it discards field changes. By then
`filename-renamed` has already fired, so plugin data has moved to the new name
and `apply` writes against `new_id`. Every call is wrapped in try/except by the
dialog: a failing tab logs and never blocks the rename.

**A document can be opened here without renaming it.** When every filename field
is left alone (the user came only to set a project or a periodicity), there is
nothing to rename: `util.filename_rename` would return `False`, which also means
"the rename failed". The dialog checks `util.filename_rename_needed(source,
target)` first and, when no rename is due, skips the confirmation, calls
`apply(doc_id, doc_id)` with the unchanged name and closes.

For header-bar additions rather than a tab (the AI "Suggest" button), connect to
the `rename-dialog-built` signal on the `actions` service instead.

### Plugin dependencies

A plugin can declare that it needs other plugins via the optional
`Dependencies` key in its `plugin_info` dict: a comma-separated list of plugin
**Names** (the `Name` field, the same key used in `plugins-used.json` and the
plugin index). The handling lives in `MiAZPlugins` (`widgets/configview.py`):

- **Enable**: before enabling a plugin, its full dependency chain is resolved
  (recursively). If every missing dependency is installed but disabled, a
  confirmation dialog offers to enable the whole chain, then enables the
  requested plugin. If any dependency is not installed, an error dialog names
  it and the enable is aborted.
- **Disable**: disabling a plugin that other enabled plugins depend on is
  warned and blocked. A dialog lists the dependents; the user must disable
  those first.

No backend change is needed: `create_plugin_index` stores the whole
`plugin_info` dict verbatim, so `Dependencies` flows into
`index-plugins.json` automatically.

### Vetoable activation

A plugin can refuse to be enabled by **raising from `do_activate()`**. The
loader (`_activate_plugin_instance` / `load_plugin` in `pluginsystem.py`)
catches the exception, unloads the half-loaded plugin, and returns `False`;
`MiAZPlugins._enable_single` then does not write it to `plugins-used.json`. The
plugin shows its own dialog before raising. `MiAZOCR` uses this to refuse
activation (with install instructions) when `ocrmypdf` is not on `PATH`.

## Environment paths

| Variable | Path |
|---|---|---|
| `GPATH['ROOT']` | `~/.local/share/MiAZ` |
| `GPATH['PLUGINS']` | `~/.local/share/MiAZ/resources/plugins` |
| `LPATH['ROOT']` | `~/.MiAZ` |
| `LPATH['PLUGINS']` | `~/.MiAZ/opt/plugins` |
| `LPATH['CACHE']` | `~/.MiAZ/var/cache` |
| `LPATH['LOG']` | `~/.MiAZ/var/log` |
| `LPATH['VAR']` | `~/.MiAZ/var` |
| `LPATH['WWW']` | `~/.MiAZ/var/www/html` (webserver / Browser root) |
| `LPATH['CONF']` | `~/.MiAZ/etc` |
| `LPATH['REPOS']` | `~/.MiAZ/var/repos` |
| `LPATH['DB']` | `~/.MiAZ/var/db` |
| `LPATH['TMP']` | `~/.MiAZ/var/tmp` |
| `LPATH['REPO']` | `repository root` |

## Coding conventions

- **Python 3.9+ compatible**,  no `X | Y` union syntax in annotations
- **PEP 8**: `snake_case` methods/vars, `PascalCase` classes, `_` prefix for private
- **Signal handlers**: `_on_<widget>_<signal>`
- **No bare `except:`**,  always catch `Exception as e` or specific types
- **No `print()`**,  use `logging.getLogger(__name__)`
- **Backend**: no GTK/Adw/Gdk widget imports (GObject/GLib/Gio signals are fine), no side-effects on import
- **Frontend**: no direct file I/O, always call backend APIs
- **Threading**: `run_in_background(fn, on_done, on_error, name)` from `backend/tasks.py`, not a raw `threading.Thread`. It marshals the callbacks back with `GLib.idle_add` and, with no `on_error`, logs the failure with its traceback instead of letting it die in the worker:
  ```python
  from MiAZ.backend.tasks import run_in_background

  run_in_background(lambda: self._scan(path),
                    on_done=self._apply,          # runs on the main loop
                    on_error=self._release_busy,  # optional; logged either way
                    name='workspace-scan')
  ```
- **Architectural rules are tested**, not just written here: `tests/test_boundaries.py` fails the build when the backend imports a GUI toolkit, or when a frontend module calls `os.unlink` / `shutil.copy` and friends instead of the util service. Exemptions go in `FS_ALLOWED` with a reason, and a third test removes them once they stop being needed.
- **GTK4 list-model chain** (Workspace, `widgets/columnview.py`): `Gio.ListStore` → `Gtk.SortListModel` → `Gtk.FilterListModel` → `Gtk.MultiSelection` → `Gtk.ColumnView`
- **User text in an Adw row is not markup**: `Adw.ActionRow(use_markup=False)` and *then* `set_title(name)`. Rows parse their title as Pango markup by default, so "Smith & Sons" shows nothing; with both in one call GTK still parses the title first (`tests/test_markup.py`). Escaping with `GLib.markup_escape_text` works too
- **No GTK3**: no `GtkListStore`, `GtkTreeView`, `GtkDialog` subclassing
- **Filechooser**: `Gtk.FileDialog` (async GTK4 API), not `Gtk.FileChooserDialog`


## User help (`help/`)

The user help is a static site built by KB4IT with its `apphelp` theme and
published to `https://t00m.github.io/MiAZ/` by `.github/workflows/help.yml`.
`docs/` is unrelated: it is gitignored and holds private notes.

- `help/source/*.md`: one page each, flat (no subfolders). Frontmatter keys
  `DocType`, `Section`, `Order`, `Summary` (160 characters at most) and
  `Feature` are required; `Feature` and `Level` values must be in the
  vocabulary in `help/config/repo.json`. Images go in
  `help/source/resources/images/`.
- **Sections are user goals**, in this order, with `Order` ranges:

| Order | Section | For |
|---|---|---|
| 1xx | Get started | first use, the naming idea |
| 2xx | Add and name documents | adding, renaming, Review |
| 3xx | Find documents | search, filters, views |
| 4xx | Notes and projects | notes on documents, documents of one matter |
| 5xx | Repositories | repositories, their settings, plugins on and off, backup |
| 61x-67x | Plugins for documents | one page per plugin (Import, Export, Annotation, ...) |
| 68x | Plugins for the repository | Health, History, Stats plugins |
| 69x | Plugins for the window | Interface plugins |
| 7xx | Reference | shortcuts, settings, command line, FAQ, tips |
| 9xx | For developers | contributors |

  Each section may hold any `DocType`. A tip or an FAQ answer lives on the page
  of its topic; `tips.md` and `faq.md` keep a short version and a link.
- **Every bundled plugin has a page** `plugin-<module>.md` with
  `HelpId: plugin-<short name>`, and its `Help=` key (`.plugin` and
  `plugin_info`) is `https://t00m.github.io/MiAZ/go.html?id=<id>`, listed in
  `contract.txt`. `tests/test_help.py` fails for a plugin without one.
- **Diátaxis.** Every page is exactly one `DocType`: `Tutorial`,
  `How-to guide`, `Reference` or `Explanation`, spelled exactly so. The theme
  leaves out a page without a valid one and fails the build; the old `Kind` key
  is refused. A page that needs two types becomes two pages linked with
  `Related` (the MiAZOikos help is the example). `Layout: faq | tips |
  troubleshooting` changes only the rendering. `help/source/dev-help.md` has
  the table.
- `HelpId: id` or `HelpId: id=#anchor` gives a page a stable name. The app opens
  a topic as `go.html?id=<id>`, which redirects to the page.
- `help/config/contract.txt` lists the help ids and `page.html#anchor` pairs the
  application opens. The build fails when one is missing, so add the line in the
  same commit that makes MiAZ open a new topic, and never rename a heading id
  (`## Title {#id}`) that the contract names.
- Link between pages with `[text](page.md#anchor)`; KB4IT rewrites it to `.html`.
- Build locally: `pip install 'KB4IT>=0.8'` (0.8.0 is the first release with
  `DocType`), then `kb4it build help/config/repo.json --force` and open
  `help/target/index.html`.
- **KB4IT is a build dependency of the help, never a runtime one.** Where it
  comes from on each route:

  | Route | KB4IT | Help installed |
  |---|---|---|
  | git clone + meson | on `PATH`, 0.8+ (`find_program(version: '>= 0.8')`) | built; without it, a hand-built `help/target` or none |
  | `build_all.sh` / `create_rpm.sh` / `create_deb.sh` | required on `PATH`; `lib/source_export.sh::miaz_build_help` builds it into the export | always (stops otherwise, unless `MIAZ_SKIP_HELP=1`) |
  | rpm source tarball, distribution rebuild | not needed: the tarball carries `help/target` | always |
  | AppImage (`build_in_container.sh`) | `KB4IT==0.8.0` in `/opt/kb4it`, `-Dhelp=enabled` | always |
  | GitHub Pages (`help.yml`) | `KB4IT==0.8.0` | the website |

  `pyproject.toml` declares it as the `help` extra. Keep the 0.8.0 pins in
  `help.yml` and `build_in_container.sh` equal.
  `help/target/` and `help/var/` are build output and ignored.
- CI builds every change under `help/` on main and on `X.Y` branches, and
  deploys from `main` only. Settings > Pages > Source must be "GitHub Actions".
- Keep `reference-shortcuts.md` in step with `services/shortcuts.py`;
  `tests/test_help.py` fails when a shortcut is missing from it.
- The "Developers" section (`dev-architecture.md`, `dev-setup.md`,
  `dev-plugins.md`, `dev-help.md`) holds the essentials for contributors.
- Quote a frontmatter value that contains `: ` (`Summary: "A: b"`). KB4IT drops a
  page whose frontmatter is not valid YAML and still exits 0;
  `tests/test_help.py` catches it.

**Opening the help from the application.** `actions.open_help(help_id=None)`
shows a topic in `MiAZHelpWindow` (`widgets/helpwindow.py`, widget
`help-window`), a top-level `Adw.Window` with a `WebKit.WebView`. One window
serves every topic and closing it only hides it. F1 and the main menu Help item
open `first-steps`; the Keyboard Shortcuts window stays on Ctrl+?.

`backend/help.py` builds the address: `ENV['GPATH']['HELP']/go.html?id=<id>&theme=dark|light`
when an installed copy exists (`<pkgdatadir>/help`, or `help/target` in a
checkout), else `https://t00m.github.io/MiAZ/go.html?...`. A malformed id falls
back to `first-steps`. Navigation outside the help (the "Edit this page" link,
any external site) is cancelled and opened in the web browser, and the theme
parameter follows `Adw.StyleManager` when the desktop switches scheme.

The Browser page also lists the help, as the last dropdown entry
(`HELP_KEY = ':miaz-help'` in `widgets/browserpage.py`, label "MiAZ Help"). It
loads the landing page from the same place (`help_home_uri`), with the full site
navigation rather than `?embed=1`, because the Browser header has no topic list
or search of its own. Links out of the help open in the web browser there too;
plugin sites keep their old behaviour. Since the help is always listed, the
Browser tab is always visible.

Meson builds the help with KB4IT and installs it into `<pkgdatadir>/help`,
through the `help` custom target and `build-aux/meson/build_help.py`. The
script writes a copy of `help/config/repo.json` into `<builddir>/help-work`
with absolute paths, so KB4IT reads `help/source/` and writes the site into
`<builddir>/help`; nothing is written into the source tree. It runs on every
build (`build_always_stale`, under a second). The `help` option
(`meson_options.txt`) decides what happens:

| `-Dhelp=` | `kb4it` on PATH | Result |
|---|---|---|
| `auto` (default) | yes, build works | built and installed |
| `auto` | yes, build fails | warning with the KB4IT problems; installs `help/target` if built by hand, else nothing |
| `auto` | no | installs `help/target` if built by hand, else nothing |
| `enabled` | required | a failed build fails the build |
| `disabled` | ignored | nothing installed |

A failure is expected from a KB4IT without the apphelp `DocType` rules (PyPI
0.7.9 and older). With no help installed the help window opens the published
site. The deb, rpm and AppImage builds have no KB4IT, so they take the `auto`
fallback.

## Build & install

```bash
# Developer install (user scope)
./scripts/install/local/install_user.sh

# Manual Meson (builds the help too when kb4it is on PATH; see "User help")
meson setup _build --prefix="$HOME/.local"
ninja -C _build
ninja -C _build install

# Uninstall
./scripts/uninstall/uninstall_user.sh

# Run without installing
PYTHONPATH=. python -m MiAZ.miaz
```

## AppImage

`scripts/packaging/AppImage/build_appimage.sh` builds a **self-contained** AppImage: it carries Python, PyGObject, GTK 4, libadwaita, libpeas 2, WebKitGTK 6.0, libsecret, poppler-utils and tesseract, plus the glibc and dynamic linker they were built with, and takes nothing from the host but the kernel, FUSE and a display. It runs on Ubuntu 22.04, which is what the AppImageHub catalog tests on; the earlier AppImage borrowed the host's Python and GTK and failed there (`Namespace Peas not available`).

- The stack comes from **Ubuntu 26.04**, so `build_appimage.sh` runs `build_in_container.sh` inside a throwaway `ubuntu:26.04` container (docker or podman). The host needs only a container engine.
- Deployment is pkgforge's `quick-sharun` (sharun): every bundled binary, WebKit's helper processes included, runs through the bundled linker. The script is pinned by commit and checksum, as are `appimagetool` and the type 2 runtime.
- The image is **SquashFS** with the standard type 2 runtime, because AppImageHub only mounts that. `quick-sharun`'s own packer makes DwarFS and is not used.
- `quick-sharun` assumes the Arch Linux layout. `build_in_container.sh` bridges the Debian differences it trips over: the stdlib staged into the arch lib dir, `dist-packages` kept in Debian's place, glycin's loaders passed from `libexec`, and ensurepip pointed at a pip wheel it carries.
- Hooks in `AppDir/bin/*.hook` run before MiAZ starts. `ca-certs.hook` points the bundled OpenSSL at the host's CA bundle (without it Python trusts no certificate on non-Debian hosts). `webkit-sandbox.hook` ships by default (`MIAZ_WEBKIT_SANDBOX_FALLBACK=0` at build time leaves it out): where unprivileged user namespaces are blocked (Ubuntu 24.04+ AppArmor), WebKit's bubblewrap sandbox cannot start and WebKit aborts the process when the first web view loads (SIGABRT, exit 134); the hook probes the bundled `bwrap` once and, only if it is refused, runs WebKit without its sandbox instead. Where namespaces work (Fedora, Arch, openSUSE, Debian, Ubuntu up to 23.10) the sandbox stays on. Pointing WebKit at the host `/usr/bin/bwrap` is not an alternative: Ubuntu grants `userns` per application binary path and ships no `bwrap` profile, and the bwrap path is compile-time, already rewritten by quick-sharun.
- `test_appimage.sh` smoke-tests an image on a clean `ubuntu:22.04`: `--help`, then a window on Xvfb.

## Existing plugins (19 with `.plugin` metadata)

Categories are those of each plugin's `.plugin` file. MiAZColumnVisibility and MiAZFullscreen were retired in 0.6: the column chooser remembers its choices (App config `workspace-columns`) and F11 is a core shortcut (`window-fullscreen`). A repository that still lists them in `plugins-used.json` loads without them.

| Plugin | Category / Subcategory | Purpose |
|---|---|---|
| HelloWorld | Help / Examples | Hello World example plugin |
| MiAZAIAssistant | Documents / Assistants | Suggest filename fields from document content with an AI provider (merged MiAZAIChat) |
| MiAZAutoScan | Documents / Import | Scan documents in background (SANE `scanimage`, source submenu) and import them |
| MiAZContacts | Documents / Contacts | Keep vCard details of senders and recipients; a Contacts view of cards. A card opens `contacts/details.py` (read, copy, write) through `show_contact(key)`, which opens the editor while there is nothing to read; `contacts/menu.py` builds the menu and the `contact.*` actions both use, and `contacts/reach.py` (no GTK) says what can be copied, opened or written to. A key may have people: `<KEY>.vcf` holds the organisation card first, then one card per person (`Contact.people`, `from_cards`/`to_cards`); import groups cards by key (`merge_cards`) |
| MiAZDoctor | Repository / Health | Every repository health check in one pass, with vocabulary repair and duplicate removal |
| MiAZExport2CSV | Documents / Export | Export the selection to a CSV file the user saves |
| MiAZExport2Dir | Documents / Export | Copy the selection to a folder, optionally in folders by date or field, with readable names |
| MiAZExport2Text | Documents / Export | Export the selected names to a text file the user saves |
| MiAZExport2Zip | Documents / Export | Compress the selection into a ZIP file in a chosen folder |
| MiAZHistory | Repository / History | Undo and redo changes, kept in a git repository inside the document folder. Code that writes a temporary file inside a repository must use a name in `TRANSIENT_PATTERNS` (`history/gitstore.py`), or git may record it, or fail when it goes away |
| MiAZImportFromScan | Documents / Import | Launch the user's scanning application or command |
| MiAZImportFromZip | Documents / Import | Import documents from a ZIP file |
| MiAZInsights | Repository / Stats | Insights into the repository (totals, activity heatmap, rank movers, country map) published to the Browser page |
| MiAZOCR | Documents / Annotation | Extract text from PDFs with OCR and save it as a note, from the menu or as `miaz ocr`; vetoes activation if `ocrmypdf` is missing |
| MiAZOikos | Documents / Annotation | Record documents as income or expense (amount + ISO currency, per document in `data/MiAZOikos.json`) and chart the totals of the selection per currency in a workspace view (`add_workspace_view`, Cairo chart); `oikos/money.py`, `ledger.py`, `aggregate.py` have no GTK |
| MiAZPeriodicity | Documents / Periodicity | Set document periodicity |
| MiAZRelated | Documents / Search | Show the documents belonging to the same case |
| MiAZSendMail | Documents / Export | Open a new message in the desktop's mail client through `xdg-email` with the selection attached; a Send to choice from MiAZContacts addresses when that plugin is loaded; `mailout/compose.py` has no GTK |
| MiAZWSFont | Interface / Accessibility | Modify workspace font name and size |

`MiAZInsights` is the reference example for the WWW-publish + Browser-page pattern; `MiAZAutoScan` and `MiAZOCR` show background-thread work and vetoable activation.
