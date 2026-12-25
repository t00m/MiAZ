---
DocType: How-to guide
Feature: Documents, Search
HelpId: projects, plugin-projects
Order: 420
Related: howto-notes.md, howto-search-filter.md, plugin-miazoikos.md
Section: Notes and projects
Summary: Gather the documents of one matter, see what is still missing, and start again next year.
---

# Manage projects

A project gathers the documents of one matter: a tax return, a car, a school
year. It says what you have and what is still missing. A document can belong
to several projects, and its name never changes because of them.

Projects are on the **Projects** page, beside Documents and Notes
(<kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>P</kbd>). The list shows the nearest
date first. **Show archived projects** brings back the ones you put away.

## Create a project {#create}

1. On the Projects page press **+**, or **New project…** when there is none.
2. Give it a title. An icon, a period, a deadline, how often it
   [repeats](#copy) and a description are optional.
3. Choose **Create**.

**Edit…** in the menu of the project changes all of it later. The status
(Open, Waiting, Done, Archived) is a list on the page itself. An archived
project leaves the sidebar filter and keeps its documents.

## Put documents in it {#assign}

- **Several at once**: select them in Documents and choose **Add to project…**
  (<kbd>Ctrl</kbd>+<kbd>P</kbd>). Tick the projects, or name a new one there. A
  dash means that only some of the documents are in that project.
- **While renaming**: press <kbd>F2</kbd> and use the **Projects** tab.
- **From the project**: **Add…** beside Documents.
- **By themselves**: give the project a rule, below.

**Remove from all projects…** (<kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>P</kbd>)
names the projects and asks first.

To see the projects of each document in **Details**, turn on the **Projects**
column in **Choose the columns to show**. It leaves archived projects out.

## Let documents join by themselves {#rule}

Under **Rule** press **Add…** and describe the documents: a sender, a purpose, a
group, a text, dates. **Use the filters of the sidebar** copies the filters you
have set. The dialog names the documents that join before you save.

The quickest way is to start from a document you already have:

1. In the menu of a document of the project choose **Add others like this…**.
   For a document that is not in the project, press **Add…** under **Rule** and
   then **Start from a document…**.
2. MiAZ fills in who sent it and its purpose, and the period of the project as
   the dates. **Use** beside another field asks for that value too.
3. To narrow it, press one of the **words of its concept**, for example a number
   plate. Only one text can be asked for: press the word again to drop it, or
   type a longer text in **Concept has this text**.
4. Read the names at the bottom, then choose **Save**.

Several rules add up: a document that fits any of them is in the project, and
so are the ones you add later. Such a document is marked **By its rule**.

- **Remove from the project** on one of them keeps it out for good.
- **Keep in the project whatever its name** makes it stay even if you rename it.
- Removing a rule asks whether its documents stay or leave.

## List what you expect {#expected}

Under **Expected documents** press **Add…** and name a document you need, for
example "Bank certificate". Describe how it looks and MiAZ suggests the
document when it arrives; press **Accept** to confirm. MiAZ never decides that
on its own.

When you add or rename a document that fits, a message says so and **Show**
opens the project. Until you confirm it, the list of projects says
**1 to confirm**.

To expect again what you had last year, press **Start from a document…** and
choose last year's. MiAZ takes its sender and purpose, and names the line after
its concept without the year. For a document of the project, **Expect one like
this…** in its menu does the same.

Each line stands for one document. If several look like it, add a line for each
and press a word that tells them apart.

**Needed by** gives one document a date of its own, for example a certificate
you need in March for a return due in June.

The menu of each line has **Choose document…**, **Not needed…** (with a reason)
and **Mark as missing**. The bar and the list of projects count what is missing.

## See what is due {#dates}

The dates that count are the deadline of a project and the **Needed by** date of
each document still missing. Projects that are Done or Archived have none.

- The number on the **Projects** button says how many projects have a date in the
  next 14 days or already past.
- The list of projects names the nearest date of each, with a warning sign in the
  same cases, red when it is late.
- The [Calendar view](reference-views.md#calendar) marks the days and lists the
  dates of the month or year above it. Press one to open its project.

MiAZ shows these while it is open. It sends no reminders.

## Write notes on it {#notes}

**Add…** beside **Notes** writes a note about the project itself: who to call,
what was agreed, what is still open. It is a note like those on documents, in
Markdown, with a category, a priority and a status.

The same list shows the notes of the documents in the project, marked with a
pin and the document they are on. They are the same notes, not copies: a change
made here is a change to the note of the document.

- Press a note to read or edit it. Its menu goes to its document, or deletes it.
- **Show … OCR texts** adds the text read by [OCR](plugin-miazocr.md), left out at
  first because it was not written by you.
- **Show in Notes** opens the [Notes page](howto-notes.md#page) with these notes
  and no others. There, **Attach to…** moves a note to another project or to a
  document, and a note on a document to a project.

The **Description** of a project is a different thing: a few lines at the top of
its page, changed with **Edit…**.

## Work on a project {#work}

**Work on this project** shows its documents and keeps a banner above them.
Every document you add meanwhile joins the project. **Stop** ends it.

**Show documents** only filters the Documents page, the same as choosing the
project in the sidebar. A project shows its documents whatever their date, and
also the ones waiting for review.

## Do it again next year {#copy}

**Copy as new project…** moves the year in the title, the period, the deadline
and the dates of the rule, and marks every expected document as missing. The
documents and the notes stay in the old project. The dates of the expected
documents move too.

For a project that comes back, choose how often under **Repeats** in **Edit…**.
When you set its status to Done or Archived, its page offers **Create the next
one…**, with the dates already moved by that time. Nothing is created until you
confirm.

**Save as template…** keeps the rule and the expected documents under a name.
**New project** then offers it, in every repository.

## Hand it over {#export}

**Export…** writes the documents to a ZIP file or a new folder, with readable
names if you want, and an index to open in a browser or a spreadsheet. The
index also lists what is missing.

**Include notes** adds the notes of the project and of its documents to the
index, without OCR text. It is off: notes are often not for the person you give
the package to.

With [MiAZOikos](plugin-miazoikos.md) turned on, the page adds up the income and
expenses of the project, per currency.

From a terminal, see [`miaz project`](reference-command-line.md#project).

## Delete a project {#delete}

**Delete…** in the menu of the project asks first. The documents and their notes
stay. The notes on the project itself stay too, unless you tick **Also delete
its notes**. The Notes page lists the ones you kept, under **Deleted projects**,
and a new project with the same title starts without them.

## When a document goes missing {#lost}

MiAZ follows every rename it makes. A document renamed or deleted by another
program stays in the list with a warning: **Find it…** says which document it is
now, **Forget it** takes it out.

## Projects from earlier versions {#migration}

Up to 0.5 projects were a plugin. Opening a repository brings them over once:
the ones with documents or turned on are open, the rest are archived. The old
files stay where they were, and earlier versions still read them, but changes
made in one version do not reach the other.

Each project is a small file in `.conf/projects/` of the repository, and its
notes are in `.conf/notes/data/projects/`.
