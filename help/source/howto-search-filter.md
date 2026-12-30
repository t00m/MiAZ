---
DocType: How-to guide
Feature: Search
HelpId: search
Level: basic
Order: 310
Related: reference-views.md
Section: Find documents
Summary: Narrow the documents with the search boxes, the date and the field filters in the sidebar.
---

# Search and filter documents

The sidebar on the left holds every filter. If it is hidden, press
<kbd>F9</kbd>, or <kbd>Esc</kbd> while the document list has focus. All filters combine: a document is shown only when it passes
every one.

## Search {#search}

- **Search in all fields** (<kbd>Ctrl</kbd>+<kbd>F</kbd>): any part of any
  field or its description, for example a sender's name.
- **Search in Concept field** (<kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>F</kbd>):
  only the Concept.

## Filter by date {#date}

The date filter shows recent periods first: **This month**, **Since past
month**, **Since last 3 months** and so on up to **Since ten years ago**, then
**Future**. Each calendar year your documents use comes next, newest first
(for example **2026**, **2025**), and **All documents** is last. Pick a year to
see that year from January to December; pick **All documents** to see
everything.

A repository opens on **Since last year**, the last twelve months. When it has
no documents from that time, MiAZ picks the nearest longer period that has some.
To open on another period, such as **All documents**, change **Documents shown
when it opens** in [Repository settings](reference-repository-settings.md); each
repository has its own.

Documents with the unknown date `99991231` are in no year.

## Filter by field {#fields}

Pick a value in the Country, Group, Sent by, Purpose or Sent to filter. Each
one lists only the values the documents on screen use, so the lists shrink as
you narrow.

Below them, **Only with notes** keeps the documents that have notes. Enabled
plugins add their own filters after a separator, for example
[income or expense](plugin-miazoikos.md#missing) or periodicity.

## See and remove active filters {#tags}

While the sidebar is open, every control that narrows the list is painted in
the colour of its field: the date in blue, a group in yellow, and so on, the
same colours the field pills use. The two searches and plugin filters, such as
a project or a periodicity, share one teal colour. A control back on **Any**
(or the date on **All documents**, or an empty search) loses its colour.

While the sidebar is hidden, the same filters show as tags in a **Filtered
by** row above the documents. Click a tag to remove that filter.

A list of documents opened from somewhere else, such as **Show** in
Repository health, has no sidebar control. Its tag, **Showing: …**, sits in
the **Show** bar next to the views; click it to see every document again.

To remove every filter, press **Clear all filters** in the header bar, or
<kbd>F8</kbd>. Clearing shows all documents again, whatever their date. When nothing matches, the empty page
has a **Clear filters** button too.

The bottom of the sidebar says how many documents are shown out of the
repository total, such as **1,291 of 1,322 documents**, and how many are
selected.
