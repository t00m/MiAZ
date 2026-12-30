---
DocType: Reference
Feature: Settings
HelpId: settings
Order: 720
Related: reference-repository-settings.md
Section: Reference
Summary: What the Settings window holds, for the whole application.
---

# Application settings

Open with <kbd>Ctrl</kbd>+<kbd>,</kbd>. These settings apply to every
repository; what belongs to one repository is in [Repository
settings](reference-repository-settings.md).

## Preferences {#preferences}

| Item | Meaning |
|---|---|
| Active repository | the repository on screen; picking another switches to it, see [Create and switch repositories](howto-repositories.md#switch) |
| Display sidebar toggle button | shows the header bar button that hides or reveals the sidebar; <kbd>F9</kbd>, or <kbd>Esc</kbd> in the document list, works either way. In a narrow window the button always shows, whatever this says |
| Show bar | how the view buttons and **Review** above the documents are labelled: *Icons and text* (the default), *Icons only* or *Text only*. When the window has no room for the text, the views show icons only, whatever this says; the text comes back as the window gets wider |
| Actions bar | how the buttons that act on documents (**Add**, **Open**, **Preview**, **Rename…**, **Copy names**, **More**, **Move to Trash**) are labelled: *Icons and text*, *Icons only* or *Text only* (the default). When the text does not fit, the buttons show icons, and **Move to Trash** keeps its text. With icons only, hover a button to read its name |
| List icons | size of the file type icons in the **Type** column of the Details view: *16 px* (the default), *24 px* or *32 px* |
| Card icons | size of the file type icon shown in place of a preview in the Grid view: *32 px*, *48 px* (the default) or *64 px* |
| Colour file type icons | gives each file type its own colour (PDF red, images purple, documents blue, spreadsheets green, presentations orange, archives brown, text grey). Off by default: the icons then take the colour of the text around them |

## External libraries {#libraries}

Some plugins need Python libraries that MiAZ does not ship, for example the AI
providers of the [AI Assistant](plugin-miazaiassistant.md). MiAZ installs them
in a private environment in your home folder (`~/.MiAZ/opt/venv`), never into
the system Python.

| Action | Does |
|---|---|
| Install / Update | downloads and installs the libraries the enabled plugins ask for |
| Remove | deletes them |

The row lists each installed library and the plugins that need it.

## Backup & Restore {#backup}

Backs up or restores a repository's documents, configuration or both. See
[Back up and restore](howto-backup-restore.md).
