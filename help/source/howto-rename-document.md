---
DocType: How-to guide
Feature: Renaming
HelpId: rename-document
Level: basic
Order: 220
Section: Add and name documents
Summary: Rename a single document with the rename dialog, and let MiAZ detect fields for you.
---

# Rename a document

1. Select the document and press **Rename…** in the **Actions** bar above the
   document list, or <kbd>F2</kbd>.
2. Fill in or correct the seven fields. **Fill from document** fills in what
   MiAZ can read from the document itself (see below). The first line at the
   top shows the new name as you go: a field you changed is tinted blue, a
   field that still needs a value is tinted amber and says why under its row.
   The second line is the current name, with how many fields changed.
   **Today**, under the calendar of the date field, puts today's date in one
   click, useful when the date is unknown (`99991231`).
3. Optionally press **Preview** to see the document's first page.
4. Press **Rename**, or <kbd>Ctrl</kbd>+<kbd>Enter</kbd>. The document is
   renamed at once.

A message at the bottom of the window says **Document renamed** and has an
**Undo** button for a few seconds. Undo puts the old name back, unless another
document has taken that name in the meantime.

## Add a value that is not in the list {#new-value}

Each list starts with **New country…**, **New group…**, **New sender…**,
**New purpose…** or **New recipient…**. Choose it, type the code and its
description, and the new value is selected.

## Use a value that is not enabled for this field {#manage-values}

A list shows only the values enabled for that field. A sender you added for an
invoice is not offered as a recipient until you enable it there.

1. Press the button at the right of the list, with the field's icon. It opens
   the manager of that vocabulary, for example **Manage recipients**.
2. Enable the value. The list in the rename dialog has it at once.
3. Close the manager and choose the value.

The same manager disables values and edits descriptions. All vocabularies are
also in [Repository settings](reference-repository-settings.md).

## Let MiAZ detect fields {#detect}

**Fill from document**, next to **Suggest** at the top of the rename window,
reads the document and fills in every field it can find. The **Suggest** menu
holds the same reading one field at a time, under **From this document**:

- **Date**: from the file's own metadata first, then from the original file
  name. See [Where the date comes from](explanation-filename-convention.md#date).
- **Country**, **Sent by**, **Sent to**: by finding one of your enabled values in
  the document text.
- **Every field**: all of the above in one pass, the same as
  **Fill from document**. A date already in the field is kept; choose **Date**
  on its own to replace it.

For a scan, MiAZ reads the text with OCR. If [MiAZOCR](plugin-miazocr.md)
has already read the document, its note is used instead, and the OCR language
chosen there is used for scans it has not read.

When nothing is found, MiAZ says why: either the text could not be read (for a
scan, run [OCR](plugin-miazocr.md) first), or the text names no country, sender
or recipient you have enabled.

Group, Purpose and Concept are never guessed. A wrong guess there is harder to
notice than an empty field.

Nothing changes until you press **Rename**, so check the result first.
