---
DocType: How-to guide
Feature: Plugins, Documents
HelpId: plugin-export2dir
Order: 622
Plugin: MiAZExport2Dir
Section: Plugins for documents
Summary: Copy the selected documents into a folder, optionally sorted into subfolders and renamed for others.
---

# Export to a folder

1. Select the documents.
2. Right-click and open **Documents > Export > Export to directory**.
3. **Select folder** for the copies. The dialog offers the folder of the last
   export; the folder chooser opens in the folder you chose last in MiAZ, or
   in Downloads the first time.
4. Optionally, open **Options**. Its subtitle says what the export will do
   while it is closed.
   - **Folders by date**: one folder per **Year**, and inside it per **Month**.
   - **Folders by field**: one folder per value of the fields you tick.
   - **Use readable names**: rename the copies with descriptions instead of
     codes, for someone who does not know MiAZ names. Hover over the row to
     see what the first selected document would be called.

   **Example** shows where one document would land.
5. Confirm.

Only the copies change. The documents in the repository keep their names.
A file already in the folder is never replaced: the new copy gets a number,
such as `Invoice (2).pdf`.

**Cancel** in the progress dialog stops after the document being copied; the
summary says how many were not exported.
