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
**Future** and **All documents**. Pick **All documents** to see everything.

After them comes one entry per calendar year your documents cover, newest
first, such as **2025**: every document dated from 1 January to 31 December of
that year. Documents with the unknown date `99991231` are in no year.

## Filter by field {#fields}

Pick a value in the Country, Group, Sent by, Purpose or Sent to filter. Each
one lists only the values the documents on screen use, so the lists shrink as
you narrow.

Below them, **Only with notes** keeps the documents that have notes. Enabled
plugins add their own filters after a separator, for example
[income or expense](plugin-miazoikos.md#missing) or periodicity.

## See and remove active filters {#tags}

Each active filter shows as a tag in the **Filtered by** row above the documents, plugin filters such as
a project or a periodicity included. Click a tag to remove that filter. To remove them all, press **Clear all filters** in the header bar,
or <kbd>F8</kbd>.

The bottom of the sidebar says how many documents are shown out of the
repository total, such as **1,291 of 1,322 documents**, and how many are
selected.
