---
DocType: How-to guide
Feature: Documents
HelpId: add-documents, add-folder=#folder
Level: basic
Order: 210
Section: Add and name documents
Summary: Add documents from a file, a whole folder, or by dragging them onto the window.
---

# Add documents

MiAZ always copies a document into the repository. The original file is not
moved or changed.

## Add one or more files {#files}

1. Press **Add** in the **Actions** bar above the document list and choose **Add new document(s)**, or press
   <kbd>Ctrl</kbd>+<kbd>I</kbd>.
2. Select the files and confirm.

## Add a folder {#folder}

1. Press **Add** and choose **Add documents from a directory**, or press
   <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>I</kbd>.
2. Pick the folder.
3. MiAZ asks whether to **Include subfolders** and shows how many files each
   choice would add. Choose and confirm.

Both choosers open in the folder you chose last in any MiAZ file chooser; the
first time, in your Downloads folder.

## Drag and drop {#drop}

Drag files or folders from your file manager onto the document list. Dropping a
folder asks the same question about subfolders.

## Files saved straight into the repository folder {#outside}

A file saved into the repository folder by another program (a browser, a
scanner, a file manager) shows up on its own. MiAZ renames it to the filename
convention, with the original name as the concept, and puts it in **Review**.
`Druckansicht.pdf` becomes `-----DRUCKANSICHT-.pdf`.

If that name is already taken, MiAZ adds a number to the concept instead of
leaving the file as it is: `-----DRUCKANSICHT_2-.pdf`. Adding documents through
the menu, by dropping them, from a ZIP file or from the scanner does the same,
so a new document never replaces one already in the repository.

!!! note
    Adding many documents at once runs in the background. The list refreshes
    once at the end instead of after every file.
