---
DocType: Reference
Feature: Search, Documents
HelpId: views
Order: 320
Related: howto-search-filter.md
Section: Find documents
Summary: The six ways to see documents, the preview and the column chooser.
---

# Views

The buttons at the left of the **Show** bar switch the view. All views show the
same filtered documents and share one selection. A right click selects the
document under the pointer, unless it is already among the selected ones.

MiAZ remembers the view you chose last and opens on it, in every repository. In
every view of documents, <kbd>F2</kbd> renames the selected
document and <kbd>Delete</kbd> deletes the selected ones. From Details, Grid
and Filenames you can drag the selected documents into another application,
such as a mail program; it gets a copy.

| View | Shortcut | Shows |
|---|---|---|
| Details | <kbd>Ctrl</kbd>+<kbd>1</kbd> | a table with one column per field |
| Grid | <kbd>Ctrl</kbd>+<kbd>2</kbd> | a thumbnail per document |
| Timeline | <kbd>Ctrl</kbd>+<kbd>3</kbd> | documents from newest to oldest, each told in words, with the years marked |
| Conversations | <kbd>Ctrl</kbd>+<kbd>4</kbd> | documents grouped by matter and told in words, sent on one side, received on the other |
| Filenames | <kbd>Ctrl</kbd>+<kbd>5</kbd> | the plain file names |
| Calendar | <kbd>Ctrl</kbd>+<kbd>6</kbd> | how many documents each day holds, by month or by year |

Plugins can add more views, for example **Income and expenses** and
**Contacts**.

## Pages {#pages}

The switcher in the middle of the header bar moves between the pages of the
workspace: **Documents**, **Browser**, **Notes**, **Projects** and any page a plugin adds.
In a narrow window the header bar has no room for it, so the same switcher
appears along the bottom of the window instead.

## Details {#details}

- Click a column header to sort by it.
- **Choose the columns to show** (<kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>K</kbd>)
  hides or shows columns. MiAZ remembers the choice, for every repository.
- When the table gets narrow, columns give way in this order: **Amount**,
  **Notes** and **Projects**, **Sent by**, **Sent to**, **Type**, **Country**, **Group**,
  **Purpose** and last **Date**. **Concept** always stays. They come back as
  the table widens. Meanwhile their entries in the column chooser are greyed
  out; your choice is kept.
- <kbd>F11</kbd>, or **Fullscreen** in the main menu, fills the screen with
  MiAZ; press it again to leave.
- **Type** column: an icon for the kind of file: PDF, image, text, document,
  spreadsheet, presentation, archive, or a plain page for anything else. MiAZ
  draws these icons itself, so they look the same on every desktop. **List
  icons** in [Preferences](reference-settings.md) sets their size, and
  **Colour file type icons** gives each kind of file its own colour.
- **Notes** column, first: a pin and how many notes a document has.
- **Projects** column: the projects each document is in, archived ones left out.
  It is hidden until you choose it.
- **Copy** column: appears after a duplicate check finds documents with the
  same content.

## Grid {#grid}

The page size controls at the right of the **Show** bar set how many thumbnails a
page holds. MiAZ remembers the size.

A document MiAZ cannot preview (a spreadsheet, an office document, an
archive) shows its file type icon and its extension in place of the page. **Card icons** in
[Preferences](reference-settings.md) sets the size of that icon.

## Documents in words {#in-words}

The Timeline and Conversations views show no thumbnail. They tell each document
in two or three sentences made from its fields. Under the heading “Water damage
claim, 20/06/2025” the Timeline says:

> North Insurance sent John Doe this letter. It is filed under Insurance,
> Germany. It came 8 days after the claim from John Doe, as document 2 of 4 on
> this matter.

In Conversations the heading is the sender and the date, so the text names the
Concept instead.

The last sentence places the document among those on the same matter, which
are the ones [Conversations](#conversations) puts together. It counts the whole repository, whatever the filters show. MiAZ writes the text
from the file name and never opens the document. To see the document itself,
double-click it, or select it and press <kbd>F3</kbd>.

## Timeline {#timeline}

The newest document is at the top. Click a document to select it. Documents with an unknown date are at the end.

When the documents shown involve exactly two parties, the timeline splits into
two columns, one per side, so a correspondence reads as an exchange. With more
parties it is one column.

## Conversations {#conversations}

Documents about the same matter form one conversation. The first word of the
Concept decides the matter:

| Concepts | Conversation |
|---|---|
| `Loan_contract`, `Loan_payment_2024` | Loan |
| `AB1234_Liability`, `AB1234_Liability_2023` | AB1234 |
| `RNR_12345_Tyres`, `RNR_12345_Brakes` | RNR 12345 |
| `RNR_67890_Heating` | RNR 67890 |

When the second word is a number of four digits or more, as in the last two
rows, it counts too, so a label such as `RNR` does not join unrelated invoices.
Years and dates are not taken as such a number.

The newest document is at the top, and documents with an unknown date are at the
end. What you sent is on one
side and what you received on the other, so an invoice and its payment read as
one exchange. Case and underscores in the Concept do not matter. To
move a document to another conversation, rename it and change how its Concept
starts.

The filters choose which conversations are listed, and each one is shown whole.
Documents outside the filters are dimmed: double-click opens them, but they
cannot be selected. **Show all in Details** lists every document of the
conversation there, where they can.

With the keyboard, <kbd>Enter</kbd> on a conversation goes into it. The arrow
keys move from one document to the next and select it, <kbd>Enter</kbd> opens
it, and <kbd>Menu</kbd> or <kbd>Shift</kbd>+<kbd>F10</kbd> opens its menu.
<kbd>Ctrl</kbd>+<kbd>A</kbd> selects the documents of this conversation only.

**Only exchanges** leaves out the matters with a single document. MiAZ remembers
your choice.

## Calendar {#calendar}

The calendar counts the documents shown per day. A day with documents is
tinted and carries a badge with the count; today has an outline. The actions on
selected documents are hidden here; your selection is kept.

- **Month** shows one month. Each day has the first two concepts of its
  documents, when the window is wide enough; hover over it to read more.
- **Year** shows the twelve months of a year, smaller. Click a month name to
  open that month.
- The arrows move one month, or one year in **Year**. **Today** goes back to
  the current month.
- The count next to the month or year, such as **13 documents**, shows all
  the documents of that month or year in **Details**.
- Click a day with documents to see them in **Details**. A **Showing: Day …**
  tag in the **Show** bar says so, or **Showing: January 2026** for a month;
  remove it to go back. Back in the calendar that tag is left out, so the
  other days keep their counts.

- Days with a [project deadline](howto-projects.md#dates) carry a mark, and the deadlines
  of the month or year are listed above the calendar. Press one to open its
  project. The sidebar filters do not change them.

The sidebar filters apply to the documents, so choosing a sender counts only that sender's
documents. The date range does not: the calendar chooses its own month or
year, and a range would only leave the others empty. A line under the calendar
says so while a date range is chosen. The calendar first opens on the month of the newest document shown,
and remembers whether you last used Month or Year. Documents without a date
have no day, so a line under the calendar says how many are left out.
Weeks start on Monday.

## Preview {#preview}

<kbd>F3</kbd> opens or closes a preview of the selected document.

## Remote repositories {#remote}

Grid is unavailable while a repository is marked remote, because it reads every
file. See [Repositories on a
network](howto-remote-repository.md).
