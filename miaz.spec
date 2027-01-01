Name:           miaz
Version:        0.6.0
Release:        1%{?dist}
Summary:        Personal Document Organizer

License:        GPL-3.0-or-later
URL:            https://github.com/t00m/MiAZ
Source0:        %{name}-%{version}.tar.gz

BuildArch:      noarch
BuildRequires:  meson >= 1.5.1
BuildRequires:  ninja-build
BuildRequires:  python3-devel
BuildRequires:  gettext
BuildRequires:  desktop-file-utils
BuildRequires:  libappstream-glib

Requires:       python3 >= 3.9
# Fedora's ensurepip installs from the system pip instead of a bundled wheel,
# so creating the external-libraries venv needs python3-pip on the host.
Requires:       python3-pip
Requires:       python3-gobject
Requires:       gtk4
Requires:       libadwaita
Requires:       libpeas
Requires:       libpeas-loader-python
Requires:       webkitgtk6.0
Requires:       libsecret
Requires:       iso-codes
Requires:       poppler-utils
Requires:       tesseract
Requires:       tesseract-langpack-eng
Requires:       ocrmypdf
Recommends:     python3-keyring

%description
MiAZ is a GTK4/Libadwaita desktop application that organises personal
documents by enforcing a strict 7-field filename convention:
{date}-{country}-{group}-{sentby}-{purpose}-{concept}-{sentto}

The directory is the database, no external database required.

%prep
%autosetup

%build
%meson -Dprofile=release
%meson_build

%install
%meson_install
%find_lang miaz

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/io.github.t00m.MiAZ.desktop

%post
glib-compile-schemas %{_datadir}/glib-2.0/schemas &> /dev/null || :
update-desktop-database &> /dev/null || :
touch --no-create %{_datadir}/icons/hicolor &> /dev/null || :

%postun
glib-compile-schemas %{_datadir}/glib-2.0/schemas &> /dev/null || :
update-desktop-database &> /dev/null || :
if [ $1 -eq 0 ] ; then
    touch --no-create %{_datadir}/icons/hicolor &> /dev/null || :
    gtk-update-icon-cache %{_datadir}/icons/hicolor &> /dev/null || :
fi

%posttrans
gtk-update-icon-cache %{_datadir}/icons/hicolor &> /dev/null || :

%files -f miaz.lang
%license data/docs/LICENSE
%doc README.md CHANGELOG.md
%{_bindir}/miaz
%{_datadir}/MiAZ/
%{_datadir}/applications/io.github.t00m.MiAZ.desktop
%{_datadir}/icons/hicolor/scalable/apps/io.github.t00m.MiAZ.svg
%{_datadir}/glib-2.0/schemas/io.github.t00m.MiAZ.gschema.xml
%{_datadir}/metainfo/io.github.t00m.MiAZ.metainfo.xml

%changelog
* Wed Nov 25 2026 Tomás Vírseda <tomasvirseda@gmail.com> - 0.6.0-1
- New Calendar view (Ctrl+6) counts the shown documents per day, by month or year; a day or a month opens its documents in Details
- A repository opens on the documents of the last year; Repository settings lets each one open on another period
- New MiAZSendMail plugin: send the selected documents with your mail client, to the addresses MiAZContacts knows
- MiAZContacts keeps several people for one sender or recipient, and a contact opens to read, copy and write to, with every action in one menu
- Projects have a page of their own: a deadline, a list of tasks to tick, categories to group them, a copy for next year, templates, and an export to hand over
- A task can be linked to the document that completes it, and project deadlines show on the Projects button and in the calendar
- A project has notes, and shows those of its documents beside them
- With MiAZContacts on, a project lists who sent and received its documents, ready to write to
- The Notes page shows the note beside the list, changes several at once, goes to the document, and repairs notes that lost theirs
- Timeline and Conversations tell each document in two or three sentences instead of a thumbnail, so many more fit on the screen
- Every document action sits in one bar above the list, and active filters are coloured in the sidebar
- Repository settings is one list, and plugins are a list that says what each one does, with a switch each
- MiAZ opens on all your documents, and documents you add stay on screen, ready to rename
- Rename applies at once and can be undone; Fill from document reads the fields for you
- A header bar button switches repository, and the right-click menu is one level flatter
- Dark mode has its own colours, icons follow the theme, and a narrow window or a phone keeps everything within reach
- Deleted documents go to the Trash, and long work such as OCR or a batch import can be stopped
- Dialogs open over the window you are working in, never hidden behind another one
- Fullscreen (F11) and the column choice are part of MiAZ; the MiAZFullscreen and MiAZColumnVisibility plugins are retired

* Fri Oct 02 2026 Tomás Vírseda <tomasvirseda@gmail.com> - 0.5.0-1
- F1 opens the help in a window of its own, with a page for every feature and every bundled plugin. It works offline, follows the light or dark style, and is also in the Browser tab and at t00m.github.io/MiAZ
- The keyboard shortcuts list moved from F1 to Ctrl+?
- New MiAZOikos plugin: record a document as an income or an expense, with its amount and currency, for one document or many at once
- MiAZOikos adds up the selected documents, or every document on screen when none is selected, per currency, as cards and a chart grouped by year, month, group, sender or purpose
- MiAZOikos adds an Amount column to the Details table, expenses negative in red and incomes in green, and a sidebar filter for incomes, expenses and documents still to record
- Plugins can now add a column to the Details table and a filter to the sidebar

* Wed Sep 16 2026 Tomás Vírseda <tomasvirseda@gmail.com> - 0.4.0-1
- The AppImage carries its own Python, GTK, libadwaita, libpeas and WebKit, so it runs on distributions that ship none of them. It also knows how to update itself
- Background work has a place in the header bar: what is running, how far it has got, and what failed. A job that failed used to disappear without saying anything
- A large import says which document it is on and how many are left, and its bar no longer reaches the end with work still to do
- Long imports and ZIP exports no longer make the desktop offer to close the window
- Two imports can no longer copy into the same repository at the same time
- Every core action has a keyboard shortcut, and the ones that used to take a combination the desktop or a text entry already owns have been moved. The shortcuts window is built from the same table the keys come from, so the two cannot drift apart
- A repository can be marked as remote, per machine, so MiAZ stops treating a mounted drive as if it were a local folder
- MiAZ starts faster: it no longer does a quarter of its startup work for a window nobody opened, nor the rest of it twice
- The document list scrolls better: a preview already rendered is not decoded again, and a document's date is not read out of the file every time something asks for it
- A maximized window comes back maximized, instead of as the size of the screen
- Stepping back over a configuration change keeps the redo
- A crash while MiAZ is starting now shows the crash dialog, instead of crashing the crash handler
- A row no longer keeps the style of an inactive document after that document has scrolled past

* Mon Sep 14 2026 Tomás Vírseda <tomasvirseda@gmail.com> - 0.3.1-1
- Switching a plugin off takes its keyboard shortcuts with it. Ctrl+P went on running MiAZProjectMgt's assign action after the plugin was disabled, against a service that was already gone
- The plugin info button works again. It showed nothing at all for seventeen of the twenty bundled plugins
- A plugin installed from a ZIP file can be enabled straight away instead of after a restart, the file is checked before anything is unpacked, and a plugin that cannot be enabled says why
- Submenus in the right-click menu open at their own size, instead of being squeezed into the height of the menu they came from
- The "document scanned and imported" toast no longer repeats forever, and neither do the three OCR ones
- The workspace shows the Copy column only when a document on screen really does have a twin
- Notes sit under Documents, then Annotation, beside the OCR action that saves what it extracts as a note
- MiAZ starts even when libpeas and python3-gobject are built against different versions, and says which two to update
- Installing no longer fails because of a stale icon cache

* Mon Aug 31 2026 Tomás Vírseda <tomasvirseda@gmail.com> - 0.3.0-1
- miaz is a real command line: add, delete, rename, search, read notes and run OCR, on a machine with no desktop toolkit installed; a plugin can add commands of its own
- Four new ways to look at the same documents: a Grid of pages, a Timeline, Conversations between the two parties of a document, and the Filenames as they are on disk
- The first page of the selected document, in the workspace and in the rename dialog, so a filename that says nothing can be settled without opening the file
- Notes are part of MiAZ rather than a plugin. They moved into the repository's own .conf/notes folder, and a repository written by an older MiAZ moves them itself when it opens
- MiAZDoctor checks a repository in one pass: names that break the convention, values nobody uses, documents with the same content, files that went missing. It can run when the repository opens, and every finding puts the documents it names on screen
- MiAZContacts reads the senders and recipients as contacts, each with an address, a phone number and an IBAN. The contact manager imports and exports them as vCard files, so they can leave as easily as they arrived
- MiAZHistory: undo and redo for the whole repository, with a history of what changed
- MiAZRelated: the documents around the one you are reading
- Documents can be dragged out of MiAZ into another application
- The window fits a phone
- Repository Settings is three tabs instead of six, and a plugin is configured in it rather than in a dialog of its own
- What acts on the documents is on a toolbar above them, along with the views, Review and a menu to choose the columns
- An empty repository can be filled again: the empty page has its own Add button, with an entry per enabled import plugin
- miaz search --from and --to work at last, and a repository written by a newer MiAZ is refused instead of opened

* Mon Aug 31 2026 Tomás Vírseda <tomasvirseda@gmail.com> - 0.2.0-1
- The keyboard shortcuts window no longer needs libadwaita 1.8, so MiAZ runs on Debian 13; the startup check now compares toolkit versions correctly against the real floors, GTK 4.10 and libadwaita 1.7
- Review mode marks a document whose content matches another one; the column sorts copies next to each other and the tooltip names the twin and says whether it is filed already
- One Suggest menu in the rename dialog covers everything that proposes filename values, in sections that say what is read locally and what is sent to an AI
- The rename dialog says what it is doing while it reads a document, and its pages are a menu instead of a row of tabs that widened with every plugin
- The date in the rename dialog is checked when you leave the field or press Rename, not on every keystroke, and a half-typed date is no longer completed into a date nobody chose
- Adding documents from a directory and copying document names are core features now, not plugins, and an import of more than twenty files runs in the background
- Backup and restore run behind a progress dialog that reports each file, instead of freezing the window
- The setup assistant asks about countries and nothing else; groups, purposes, senders and recipients start with every shipped value enabled
- A name containing an ampersand no longer blanks list columns and dialog messages
- The plugin menus are flatter and the plugin catalogue uses six one-word categories
- The deb and the rpm declare ocrmypdf and the Python venv tooling, so OCR and the external libraries work on a clean install
- Running miaz with no display says so and points at the command line, and a crash leaves a Python traceback in the log instead of a core dump
- Spanish is complete again, all 1011 strings; the never-translated German and French catalogues are gone

* Fri Aug 14 2026 Tomás Vírseda <tomasvirseda@gmail.com> - 0.1.60-1
- New release. See CHANGELOG.md for details.

* Thu Aug 06 2026 Tomás Vírseda <tomasvirseda@gmail.com> - 0.1.50-1
- New release. See CHANGELOG.md for details.

* Wed Aug 05 2026 Tomás Vírseda <tomasvirseda@gmail.com> - 0.1.40-1
- AI provider API keys are stored in the system keyring instead of plain text
- Country, Group and Purpose labels are shown in the user's language; French and German catalogues added
- Plugins can add tabs to the rename dialog: set a project or a periodicity while renaming
- Rename dialog is keyboard-friendly: typeable date, Ctrl+Enter to apply, Esc to cancel, invalid names refused
- Faster workspace on large repositories: single file changes update one row, and scans no longer touch the disk per row
- New MiAZInsights plugin page: all-years overview, period selector, activity heatmap, rank movers and a world map
- One AI plugin: MiAZAIChat merged into MiAZAIAssistant, so providers are configured once
- Adding documents is always available: it moved from an optional plugin into the app
- Optional third-party libraries install into a private virtualenv, never into the system Python
- Failed plugins are reported in the app instead of only the log, and every plugin now has an icon
- Config files are written atomically, so a crash cannot leave a half-written repository
- Fixed date filters that hid documents at month boundaries and past midnight
- Flatpak packaging is deprecated: a sandboxed build cannot reach host tools such as ocrmypdf and scanimage
- Removed the unused change journal and the MiAZNewspaper plugin

* Wed Jul 08 2026 Tomás Vírseda <tomasvirseda@gmail.com> - 0.1.30-1
- New release. See CHANGELOG.md for details.

* Mon Jul 06 2026 Tomás Vírseda <tomasvirseda@gmail.com> - 0.1.29-1
- New release. See CHANGELOG.md for details.

* Sat Jun 27 2026 Tomás Vírseda <tomasvirseda@gmail.com> - 0.1.28-1
- New plugin MiAZAIChat: chat about a document via Claude, OpenAI, Gemini, or Ollama
- Mass rename is now a core feature with a guided Concept transform dialog
- Per-repository change journal records every add, rename, and delete with import provenance
- New plugins: MiAZNewspaper, MiAZYearReport, MiAZOCR, MiAZFullscreen, MiAZColumnVisibility
- MiAZNotes renders the note body as Markdown in view mode
- Embedded localhost web server with a built-in Browser page
- Global crash handling with a log file and an error dialog
- Rename: filenames forced to uppercase; Suggest metadata from documents sharing the concept
- Sidebar filters: case-insensitive substring search with sorted entries

* Sat May 16 2026 Tomás Vírseda <tomasvirseda@gmail.com> - 0.1.26-1
- New plugin MiAZAIAssistant: AI-powered field suggestions via Claude, OpenAI, Gemini, Ollama
- New plugin MiAZNotes: attach Markdown notes to documents with faceted filtering and backup/restore
- New plugin MiAZColumnVisibility: toggle workspace column visibility
- Rename dialog: inline Add buttons on restricted-vocabulary rows
- Rename dialog: Concept autocomplete via difflib-backed Gtk.Popover
- Workspace: Adw.InlineViewSwitcher for workspace view switching
- Backend: filename_guess_date() helper probing PDF metadata, EXIF, and file mtime

* Tue May 05 2026 Tomás Vírseda <tomasvirseda@gmail.com> - 0.1.25-1
- Features:
    - Plugin system: Migrated libpeas 1.x → 2.x (Loader=python, Peas 2.0, GNOME 49 runtime)
    - Plugins: Auto-enable 6 essential system plugins when creating a new repository
    - Workspace: Sidebar migrated to Adw.Sidebar
    - Workspace: Added "Future" date filter showing documents from tomorrow to 9999-12-31
    - Repository: Auto-check empty config sections (Country, Group, Plugin, etc.) after repo activation

- Fixes
    - Backend: Fixed shell injection, file I/O leaks, JSON parsing, and infinite recursion
    - Plugin System loading: Fixed re-activation loop causing "filter already registered" errors
    - Plugins: Fixed threading, i18n, deactivation, and signal handler leaks across 7 plugins
    - Workspace: Fixed project filter race conditions and "No documents found" bug
    - Workspace: Fixed project filter race conditions, added "Future" date filter option
    - GObject: Migrated runtime signal_new() to __gsignals__, fixed cross-instance mutable dicts
    - GTK: Replaced deprecated get_style_context() with add_css_class()
    - i18n: Fixed untranslatable f-strings across all modules

- Performance
    - Repository get() caches JSON I/O instead of reading on every access
    - field_used() uses inverted index (O(1) vs O(N) per call)
    - Workspace filter: date bounds parsed once, dropdowns resolved once per pass
    - ColumnView update() uses single splice() instead of two notifications


* Sat May 03 2025 Tomás Vírseda <tomasvirseda@gmail.com> - 0.1.18-1
- Update to 0.1.18, switch build system to meson
