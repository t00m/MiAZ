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
moved or changed. The one exception is a [watched
folder](plugin-miazwatchfolder.md), whose files go to the Trash once added.

## Add one or more files {#files}

1. Press **Add** in the **Actions** bar above the document list, or
   <kbd>Ctrl</kbd>+<kbd>I</kbd>.
2. Select the files and confirm.

## Add a folder {#folder}

1. Press the arrow next to **Add** and choose **Add documents from a
   directory**, or press
   <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>I</kbd>.
2. Pick the folder.
3. If the folder holds other folders, MiAZ asks whether to
   **Include subfolders** and shows how many files each choice would add.
   Choose and confirm. A folder with no subfolders is added straight away.

Both choosers open in the folder you chose last in any MiAZ file chooser; the
first time, in your Downloads folder.

## Drag and drop {#drop}

Drag files or folders from your file manager onto the document list. Dropping a
folder that holds other folders asks the same question about subfolders.

## After adding {#after}

The list switches to the documents you just added, selected, with a
**Just added** tag above them. A new document usually still needs its name,
so it would otherwise be hidden until it is reviewed. When you added one
document, the message at the bottom has a **Rename** button that opens the
[rename window](howto-rename-document.md) on it. Click the **Just added** tag
to go back to the full list.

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
