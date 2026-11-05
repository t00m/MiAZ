---
DocType: How-to guide
Feature: Plugins, Documents
HelpId: plugin-importfromzip
Order: 613
Plugin: MiAZImportFromZip
Section: Plugins for documents
Summary: Add every document inside a ZIP file in one step.
---

# Import documents from a ZIP file

1. Enable the plugin in **Repository settings > Plugins**.
2. Choose **Import documents from ZIP** from the **Add** menu or the
   right-click menu.
3. Select the ZIP file.

Every file inside is added and named the way [Add
documents](howto-add-documents.md) names a new file. Those that do not yet
have a complete name wait in Review.

Two files with the same name, in different folders of the ZIP or one in the
ZIP and one in the repository, are both kept: the second gets a number on its
concept, as in `-----SCAN_2-.pdf`. A file that cannot be copied is named in an
error message at the end.
