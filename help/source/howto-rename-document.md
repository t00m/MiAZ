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

1. Select the document and press **Rename** above the document list, or
   <kbd>F2</kbd>.
2. Fill in or correct the seven fields. **Fill from document** fills in what
   MiAZ can read from the document itself (see below).
3. Press **Preview** if you want to see the document page while you work.
4. Press **Rename**. The document is renamed at once.

A message at the bottom of the window says **Document renamed** and has an
**Undo** button for a few seconds. Undo puts the old name back, unless another
document has taken that name in the meantime.

## Let MiAZ detect fields {#detect}

**Fill from document**, next to **Suggest** at the top of the rename window,
reads the document and fills in every field it can find. The **Suggest** menu
holds the same reading one field at a time, under **From this document**:

- **Date**: from the file's own metadata first, then from the original file
  name. See [Where the date comes from](explanation-filename-convention.md#date).
- **Country**, **Sent by**, **Sent to**: by finding one of your enabled values in
  the document text.
- **Every field**: all of the above in one pass, the same as
  **Fill from document**.

Group, Purpose and Concept are never guessed. A wrong guess there is harder to
notice than an empty field.

Nothing changes until you press **Rename**, so check the result first.
