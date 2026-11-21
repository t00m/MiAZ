---
DocType: How-to guide
Feature: Plugins, Documents
HelpId: plugin-importfromscan
Order: 612
Plugin: MiAZImportFromScan
Section: Plugins for documents
Summary: Open your usual scanning application from MiAZ.
---

# Scan with your scanning application

MiAZImportFromScan starts the scanning program you already use, such as GNOME
Document Scanner, so scanning is one click away from MiAZ.

1. Enable the plugin in **Repository settings > Turn plugins on and off**.
2. In **Repository settings > Documents**, pick the **Scanner application**.
   MiAZ lists the ones it finds. To use another program, choose **Other
   command** and type the **Scanner command**, for example
   `simple-scan --device 'My scanner'`, then press the apply button.
3. Choose **Scan a document** from the **Add** menu or the right-click menu.

If no application is set or the program does not start, MiAZ says so and
**Open Settings** takes you to the place to fix it.

Save the scan from that program, then add it to MiAZ as any other file, see
[Add documents](howto-add-documents.md). To scan straight into the repository
instead, use [MiAZAutoScan](plugin-miazautoscan.md).
