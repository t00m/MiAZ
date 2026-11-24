---
DocType: How-to guide
Feature: Plugins, Documents
HelpId: plugin-sendmail
Order: 625
Plugin: MiAZSendMail
Section: Plugins for documents
Summary: Open a new message in your mail client with the selected documents attached.
---

# Send documents by email

MiAZ does not send the message itself. It opens a new message in your
desktop's default mail client, with the documents attached, and you write and
send it there. MiAZ stores no password and talks to no mail server.

1. Select the documents.
2. Press **Send by email** in the Actions bar, or right-click and open
   **Documents > Export > Send by email…**.
3. If MiAZ knows an email address for the sender or the recipient of the
   documents, tick everyone the message goes to, one or several, and press
   **Open**. Leave them all unticked to choose in the mail client.
4. Your mail client opens a new message. Check it and send it from there.

The subject is the concept of the document, or "3 documents" when there are
several, and the body lists the file names. You can change both before
sending.

## Who the message goes to {#send-to}

The list of addresses comes from the [Contacts](plugin-miazcontacts.md) plugin.
It shows every email address of the senders and recipients of the selected
documents, recipients first, and none is ticked to begin with. A sender's own
addresses come first, then those of each of its
[people](plugin-miazcontacts.md#people), shown as "Arwa Mohamed, Enpal", so you
can tick several people of one company. When the
Contacts plugin is off, or none of them
has an address, MiAZ skips the question and the message opens with no
recipient.

## Large attachments {#large}

When the documents add up to more than 25 MB, MiAZ asks first: many mail
servers refuse messages that big. Choose **Send Anyway** to go on, or
**Cancel** and send fewer documents, or a ZIP file made with
[Create a ZIP file](plugin-miazexport2zip.md).

## What it needs {#needs}

MiAZ opens the mail client with `xdg-email`, from the `xdg-utils` package.
If it is missing, MiAZ says so and shows the command to install it:

- Fedora: `sudo dnf install xdg-utils`
- Debian and Ubuntu: `sudo apt install xdg-utils`
- Arch: `sudo pacman -S xdg-utils`

Thunderbird, Evolution and KMail take the attachments. A mail client that
`xdg-email` does not know may open a message without them; MiAZ cannot tell
when that happens.

If Thunderbird was not running, the confirmation "Opened a new message" only
appears once you close Thunderbird. MiAZ stays usable meanwhile.

If the mail client does not start, MiAZ shows why: a document could not be
read, no mail client is set up on this desktop, or the mail client failed.
