---
DocType: How-to guide
Feature: Notes
HelpId: notes
Level: basic
Order: 410
Related: howto-projects.md, plugin-miazocr.md
Section: Notes and projects
Summary: Write notes on documents, find them again, and back them up.
---

# Write notes on documents

A note is text you keep next to a document: what was agreed on the phone,
why a bill was disputed, a reminder. Notes are written in Markdown.

## Add a note {#add}

1. Select one or more documents.
2. Press <kbd>Ctrl</kbd>+<kbd>N</kbd>, or right-click and choose
   **Create a new note** at the top of the menu.
3. Write the note. Under **Details** you can set the category, priority and
   status.
4. Press **Save**.

With several documents selected, the same note is filed against each of them:
useful for a batch that arrived together, such as the papers from one
appointment.

A project can have notes of its own, see
[Write notes on a project](howto-projects.md#notes).

## Find notes {#find}

- In the document list, the **Notes** column, first in the table, shows a
  pin and how many notes a document has. Hide it from the column chooser if
  you do not want it.
- In the sidebar, **Only with notes** keeps the documents that have some.
- When the one selected document has notes, a pin button appears in the
  header bar. Press it to see them.
- <kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>N</kbd>, or **See all notes…** in the
  same menu, opens the **Notes** page with every note of the repository.

## Use the Notes page {#page}

The list is on the left and the selected note beside it. Click a column title
to sort. In a narrow window the note goes under the list.

- **Search in notes** looks in the text, the document or project it is on, and
  the details.
- The lists beside it narrow by status, priority and category, and choose
  between all notes, the **Notes of the documents shown** in Documents, and
  **Orphan notes**.
- Once there are projects, another list keeps the notes on one project and on
  its documents. **Deleted projects** are notes kept when their project went.
- **Show document** goes to Documents and selects the document of the note.
  With several notes selected, it selects all their documents. For a note on a
  project it reads **Show project**.

## Change several notes at once {#several}

1. Select notes with <kbd>Ctrl</kbd> or <kbd>Shift</kbd> and click, or
   <kbd>Ctrl</kbd>+<kbd>A</kbd>.
2. Right-click, or use the buttons above the list.
3. Choose a **Status**, **Priority** or **Category**, move the notes to
   another document or project with **Attach to…**, or delete them.

The date of a note says when it was last written, so these changes keep it.

## Notes that lost their document {#orphans}

A note is an orphan when its document was deleted, or was renamed outside
MiAZ. The note is kept. The **Notes** page says how many there are, and
**Show them** lists them.

- To give one a document, select it and choose **Attach to…**. Documents with
  a similar name come first. You can choose a project instead.
- If the document comes back with the same name, for example from the Trash,
  the note belongs to it again.
- When you delete a document with notes, tick **Also delete their notes** if
  you do not want to keep them.

A rename made in MiAZ, or with `miaz rename`, takes the notes with it.

## Edit or delete a note {#edit}

Select a note in the **Notes** page, or open the notes of a document with the
pin button, and press **Edit**, then **Save** or **Discard**. In the Notes
page a double click also starts editing, and selecting another note saves what
you wrote. **Delete** asks first; it cannot be undone.

At the top of the window with the notes of a document, **Open document** opens
it, and **Show in Documents** selects it in the list and closes the window. The
window stays while you are writing a note.

## Back up and restore notes {#backup}

Right-click: the notes entries are at the top of the menu.

- **Backup notes** saves every note of the repository into a ZIP file.
- **Restore notes** brings them back from such a file.

Notes are also included in a backup of the repository configuration, see
[Back up and restore](howto-backup-restore.md).

## Notes from scanned documents {#ocr}

The [OCR plugin](plugin-miazocr.md) reads the text of a scanned PDF and saves
it as a note, so the scan becomes searchable.
