---
DocType: Reference
Feature: Repositories, Settings
HelpId: repository-settings
Order: 520
Related: howto-repositories.md
Section: Repositories
Summary: The four tabs of Repository settings, and what each one holds.
---

# Repository settings

Open with <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>R</kbd>. Everything here
belongs to the repository on screen and is stored in its `.conf` folder. The
window title is the repository's name.

One list on the left holds every page, in three parts: **General**, then
**Vocabulary**, then **Plugins**.

## General {#repository}

The repository itself, and the settings of plugins about the whole repository,
such as the health check when it opens or the changes MiAZHistory keeps.

| Item | Meaning |
|---|---|
| Name | the repository's name |
| Location | the folder holding its documents |
| Remote repository | for a folder on a network; see [Repositories on a network](howto-remote-repository.md) |
| Detected | the file system the folder is on, as the system reports it |

## Vocabulary {#metadata}

One page per vocabulary: countries, groups, purposes, senders, recipients,
and those added by plugins (currencies, periodicities, projects).

Each page has two lists:

| List | Holds |
|---|---|
| Available | every value the repository knows |
| Enabled | the values offered in the rename dialog and the filters |

**Add**, **Edit** and **Remove** act on the available values; **Enable** and
**Disable** move a value between the lists. A document whose name uses a value
that is not enabled waits for review.

## Turn plugins on and off {#plugins}

The first page under **Plugins**. The same two lists as a vocabulary: **Available** holds every installed
plugin, **Enabled** the ones this repository uses. **Enable** and **Disable**
move a plugin between them. A plugin is enabled for this repository only.

## Plugin settings {#settings}

The other pages under **Plugins** hold the settings of the enabled plugins,
one page per category: **Documents** (the default currency, the scanner, the
OCR language, the AI provider), **Interface** (the workspace font), and
**Other plugins** for an older plugin that opens its own dialog. A page is
prepared the first time you open it, so a scanner is not woken just by
opening this window.
