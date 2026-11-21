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

1. Enable the plugin in **Repository settings > Turn plugins on and off**.
2. Choose **Import documents from ZIP** from the **Add** menu or the
   right-click menu.
3. Select the ZIP file.
4. MiAZ says how many documents it holds. Press the apply button to import
   them.

The file chooser opens in the folder you chose last in any MiAZ file chooser; the first time, in your Downloads folder.

System files such as `Thumbs.db`, `desktop.ini`, `.DS_Store` and the
`__MACOSX` folder are left out. A file whose content is already a document in
the repository is skipped, so importing the same ZIP twice adds nothing; the
message at the end says how many were already there.

Every other file inside is added and named the way [Add
documents](howto-add-documents.md) names a new file. Those that do not yet
have a complete name wait in Review.

Two files with the same name, in different folders of the ZIP or one in the
ZIP and one in the repository, are both kept: the second gets a number on its
concept, as in `-----SCAN_2-.pdf`. A file that cannot be copied is named in an
error message at the end. A file that is not a ZIP archive, or one that is
damaged or protected with a password, is refused with a message saying so.
