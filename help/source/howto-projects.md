---
DocType: How-to guide
Feature: Documents, Search
HelpId: projects, plugin-projects
Order: 420
Related: howto-notes.md, howto-search-filter.md, plugin-miazoikos.md, plugin-miazcontacts.md
Section: Notes and projects
Summary: Gather the documents of one matter, list what is left to do, and start again next year.
---

# Manage projects

A project gathers the documents of one matter: a tax return, a car, a school
year. It keeps them together, with a list of tasks you tick. A document can
belong to several projects, and its name never changes because of them.

Projects are on the **Projects** page, beside Documents and Notes
(<kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>P</kbd>). The list is in order of
name, inside each [category](#category). **Show archived projects** brings back
the ones you put away.

To change the order, open the menu above the list and choose **Sort by**
**Name** or **Deadline**. Deadline puts the nearest one first, and finished
projects after the others. MiAZ remembers your choice.

## Create a project {#create}

1. On the Projects page press **+**, or **New project…** when there is none.
2. Give it a title. An icon, a category, start and end dates, a deadline and a
   description are optional. With [templates](#copy) saved, **Start from** offers
   them.
3. Choose **Create**.

**Edit…** in the menu of the project changes all of it later. The status
(Open, Waiting, Done, Archived) is a list on the page itself. An archived
project leaves the sidebar filter and keeps its documents.

The start and end dates are for you to read. They do not choose documents.

## Group projects in categories {#category}

A category keeps related projects together: every tax year under **Taxes**, the
doctors and dentists of the whole family under **Health**.

1. Open the menu above the list of projects and choose **New category…**.
2. Type its name and tick the projects that belong to it.
3. Choose **Save**.

For one project, **Edit…** in its menu has a **Category** field too. Type a name
there, or press the arrow to choose one you use already.

The list then shows the projects under the name of their category, and those
without one at the end. Press a name to fold or unfold it.

- **All its documents**: in the menu of the category choose **Show documents**, or
  pick it in the **Project** filter of the sidebar, for example **Health (all
  projects)**. Archived projects count too.
- **Choose projects…** in the same menu adds and takes out several projects at
  once. A project of another category moves to this one.
- **Rename…**, also there, changes it in all its projects. The name of
  another category joins both.
- **Remove category** takes the category off its projects. The
  projects stay.

A project has one category at most, and a category goes away with its last
project. Copies and templates keep it.

## Put documents in it {#assign}

- **Several at once**: select them in Documents and choose **Add to project…**
  (<kbd>Ctrl</kbd>+<kbd>P</kbd>). Tick the projects, or name a new one there. A
  dash means that only some of the documents are in that project.
- **While renaming**: press <kbd>F2</kbd> and use the **Projects** tab.
- **From the project**: **Add…** beside Documents.

The first two list the projects under their category. When there are many, type
part of a name or of a category in **Search projects**. What you ticked stays
ticked when the search hides it.

A document is in a project only because you put it there.

**Remove from all projects…** (<kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>P</kbd>)
names the projects and asks first.

To see the projects of each document in **Details**, turn on the **Projects**
column in **Choose the columns to show**. It leaves archived projects out.

## List what is left to do {#tasks}

Under **Tasks** write a line in **Add a task** and press <kbd>Enter</kbd>, for
example "Bank certificate". Tick it when it is done.

To put the tasks in your order, drag one by the dots on its left, or use the two
arrows on its right. A narrow window has no room for the arrows. The order is kept in copies and templates.

The menu of a task has **Edit…**, **Move up**, **Move down** and **Delete**,
which can be undone. The list of projects says how many tasks are left in each.

### Link a document to a task {#link}

When the document you were waiting for arrives, press the task to open it and
choose **Link a document…**. The documents of the project come first, then the
rest of the repository; one of those joins the project too.

- The task is ticked. You can still tick and untick any task yourself.
- The document is shown under its task, and no longer under **Documents**. It is
  still in the project: filters and exports have it.
- **Unlink** puts it back under **Documents** and unticks the task.

A task has one document at most, and a document is on one task. Linking it to
another task moves it there. Copies and templates start without links.

## See what is due {#dates}

The deadline of a project counts until its status is Done or Archived.

- The number on the **Projects** button says how many projects have a
  deadline in the next 14 days or already past.
- The list of projects says how many days are left for each, with a warning sign in
  the same cases, red when it is late.
- The [Calendar view](reference-views.md#calendar) marks the days and lists the
  deadlines of the month or year above it. Press one to open its project.

MiAZ shows these while it is open. It sends no reminders.

## Reach the people in it {#contacts}

With [MiAZContacts](plugin-miazcontacts.md) turned on, **Contacts** lists who sent
and who received the documents of the project, those with most documents first.
Each one shows its first phone and email, or **No details yet**.

- Press a contact to [read and copy its details](plugin-miazcontacts.md#read), or to
  add them when there are none yet.
- **Write** opens a new message in your mail program, to the address shown and
  with nothing attached. To send documents, use
  [Send by email](plugin-miazsendmail.md).
- Its menu has **Show its documents in this project**, **Copy email**, **Copy
  phone** and **Edit…**.

**Mostly receive documents** folds those who receive more documents than they
send in the whole repository: you and your family, as a rule. An office you only
write to can be there too. Press it to see them.

A contact is there because of the documents. It leaves the list with its last
one, and its details stay in MiAZContacts.

## Write notes on it {#notes}

**Add…** beside **Notes** writes a note about the project itself: who to call,
what was agreed, what is still open. It is a note like those on documents, in
Markdown, with a category, a priority and a status.

The same list shows the notes of the documents in the project, marked with a
pin and the document they are on. They are the same notes, not copies: a change
made here is a change to the note of the document.

- Press a note to read or edit it. For a note on a document, that window has
  **Open document** and **Show in Documents**. The menu of the note has them too,
  and deletes it.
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

**Copy as new project…** makes a project with the same description and tasks,
none of them done. The documents and the notes stay in the old one.

**One year later** moves the start, the end and the deadline by a year, and the
years written in the title and in the tasks: "Taxes 2025" becomes "Taxes 2026".
Turn it off to keep them as they are.

**Save as template…** keeps the description and the tasks under a name, without
dates. **New project** then offers it under **Start from**, in every repository.

### Manage your templates {#templates}

Open the menu above the list of projects and choose **Manage templates…**. Each
template can be renamed or deleted there, and a deletion undone.

To change what a template holds, change a project and save it as a template under
the same name. MiAZ asks before replacing the old one. Projects already made from
a template never change with it.

## Hand it over {#export}

**Export…** writes the documents to a ZIP file or a new folder, with readable
names if you want, and an index to open in a browser or a spreadsheet. Your
tasks are not in it.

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
