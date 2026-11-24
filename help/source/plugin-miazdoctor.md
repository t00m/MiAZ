---
DocType: How-to guide
Feature: Plugins, Repositories
HelpId: plugin-doctor
Order: 681
Plugin: MiAZDoctor
Related: howto-review-documents.md
Section: Plugins for the repository
Summary: Check the whole repository for problems in one pass, and repair its vocabulary.
---

# Check the health of a repository

## Run the check {#run}

1. Enable the plugin in **Repository settings > Turn plugins on and off**.
2. Right-click and open **Repository > Health > Run repository health
   check**.

To run it every time the repository opens, turn on **Check the repository
when it opens** in **Repository settings > General**. It runs in the
background. When it finds more problems than the last check did, the report
opens by itself; otherwise a message offers to **Open** it, and a clean
repository just says so. Documents waiting in Review do not open the report on
every start.

The report is a window of its own. It stays open while you work in the
document list, and **Check Again** reads the repository afresh after you have
fixed something.

## Read the report {#report}

Findings are grouped by how much they matter:

| Group | Findings |
|---|---|
| **Problems**: these stop documents being filed or found | documents that cannot be read; documents not named in seven fields; documents with an invalid date; values used by documents and missing from the vocabulary |
| **Worth cleaning**: nothing is broken, but the repository is drifting | documents of zero length; groups of documents with identical content; values described by nothing but themselves |
| **Notes**: tidying, whenever it suits | values no document uses; the duplicate check not run on a remote repository |

## Act on a finding {#act}

- **Show** narrows the document list to the documents of that finding, and
  leaves the report open. A tag in the **Show** bar marks it; remove the tag to see
  everything again.
- Click a value in **Values described by nothing but themselves** or **Values
  used by documents and missing from the vocabulary** to show the documents
  that use it. A tag in the **Show** bar names the value.
- For a value without a description, type one and press **Save**.
- For a value nobody uses, **Remove** takes it out of the vocabulary.

## Remove duplicate copies {#duplicates}

Duplicates are compared by content, not by name: the same file saved twice
under different names is found too. Each group in the report is one file, and
every line in the group is one copy of it.

1. Expand **Groups of documents with identical content**.
2. In each group, one copy is already chosen to stay, marked **Kept
   (suggested)**. The others say **Will be deleted**.
3. To keep a different copy, click its round button. The labels change to
   match.
4. Not sure the copies are the same? The folder button at the end of a line
   opens that copy.
5. Press **Delete the other copy** (or **Delete the other N copies**) and
   confirm. The copies go to the Trash, so you can still get one back from
   there; the kept one stays. A copy that could not be deleted keeps its line
   and is named in an error message.

With more than one group, **Delete All Marked Copies** on the finding's line
deletes every copy marked **Will be deleted**, in every group, after one
confirmation.

The suggestion prefers, in this order: a name MiAZ can file (seven fields,
every value in the vocabulary), a copy with notes attached, and the original
over a numbered copy (`INVOICE` over `INVOICE_2`). When nothing tells the
names apart, it takes the first in alphabetical order: check which name is
right before deleting.

The info button on the suggested line says why: it lists every other copy
with the rule it lost on. A copy with notes says
**Has notes**. Notes belong to one name, so when a copy with notes is deleted,
the confirmation offers to move its notes to the kept copy. It is ticked by
default.
