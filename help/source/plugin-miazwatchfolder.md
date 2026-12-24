---
DocType: How-to guide
Feature: Plugins, Documents
HelpId: plugin-watchfolder
Order: 614
Plugin: MiAZWatchFolder
Section: Plugins for documents
Summary: Add the files that arrive in chosen folders by themselves, and empty those folders.
---

# Add documents from watched folders

MiAZWatchFolder adds every file in the folders you choose to the repository, and
moves the original to the Trash. It suits a folder your scanner saves to, or one
synced from your phone.

!!! warning
    Everything in a watched folder is taken, also the files that are there when
    you choose it. Do not watch a folder you keep other things in, such as
    Downloads, unless you want all of them in MiAZ.

## Choose the folders {#folders}

1. Enable the plugin in **Repository settings > Turn plugins on and off**.
2. Press the arrow next to **Add** and choose **Watched folders…**, or open
   **Repository settings > Documents**.
3. Press **Add folder…** and pick a folder.
4. MiAZ says how many files it holds. Press **Watch** to start.

You can watch several folders. Each repository has its own list, and only the
repository that is open looks at its folders. If two repositories watch the same
folder, the files go to the one that is open.

The button at the end of a row stops watching that folder. It also stops a long
first import, after the file in hand.

A folder that belongs to a MiAZ repository cannot be watched.

## What happens to a file {#file}

- MiAZ looks every 10 seconds and takes a file once it has stopped changing, so a
  new file needs between 10 and 20 seconds. Files that arrive while MiAZ is closed
  are taken the next time it opens.
- The file is named the way [Add documents](howto-add-documents.md) names a new
  one, and waits in [Review](howto-review-documents.md) until its name is complete.
  A message says how many arrived, and **Show** lists them.
- If you are [working on a project](howto-projects.md), it joins that project, as
  any document you add does.
- The original goes to the Trash only after MiAZ has read the copy back and it is
  identical.
- A file whose content is already in the repository is not added again. Its
  original goes to the Trash too.

## What is left alone {#left}

- Subfolders and what is in them.
- Links, hidden files, empty files and system files such as `Thumbs.db`.
- Unfinished downloads (`.part`, `.crdownload` and similar).

Some network folders have no Trash. There the file is added, MiAZ says that the
original stays, and it is not added again unless it changes.
