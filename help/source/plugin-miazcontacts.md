---
DocType: How-to guide
Feature: Plugins, Documents
HelpId: plugin-contacts
Order: 650
Plugin: MiAZContacts
Section: Plugins for documents
Summary: Keep the names, addresses, phones and bank accounts of senders and recipients.
---

# Keep contact details

Every document names who sent it and who received it. MiAZContacts gives those
names a record: full name, addresses, phones, email addresses, web and social
profiles, bank accounts, a note, and the people who write for them. Records are
kept as vCard.

## Add details {#add}

1. Enable the plugin in **Repository settings > Turn plugins on and off**.
2. Switch to the **Contacts** view in the **Show** bar.
3. Press the card of a sender or recipient that says **No details yet**. For
   somebody no document names, press **Manage contacts…**, then **New**.
4. Fill in what you know and save.

A bank account needs both the holder and the IBAN.

## Read, copy and write {#read}

Press a card to open the details of the contact. Every value is shown in full,
with a button to copy it. **Write** opens a new message in your mail program, with
nothing attached, and **Open** opens a web page. An IBAN is copied without spaces.
Nothing can be changed there by mistake: **Edit** opens the form.

The menu of a card (the button with three dots, or a right click) has every
action:

| Entry | What it does |
|---|---|
| **Show details** | opens the details, like pressing the card |
| **Write email** | opens a new message; with several addresses, choose one |
| **Copy** | copies the email, phone, address, IBAN or all the details |
| **Show documents** | lists every document sent by or to the contact |
| **Edit…** or **Add details…** | opens the form |
| **Delete details…** | asks first, then deletes the details |

An entry that cannot work, such as **Write email** without an address, is left out.
After deleting the details, the card stays while documents name the contact.

## Manage all contacts {#manage}

**Manage contacts…**, at the end of the **Show** bar in the Contacts view, lists
every contact, also those no document on screen names. Search, add, edit, delete,
import and export them there.

## People of a sender or recipient {#people}

A sender is often a company, and several people there write to you. Keep each
of them under the same sender:

1. Press the sender's card, then **Edit**.
2. In **People**, press the add button.
3. Fill in the name, and the job title, email addresses and phones you know.
4. Save.

A person needs a name. While a person has an email, a phone or a title but no
name, the row is marked and the details cannot be saved. A person row left
empty is dropped when you save.

The sender's card shows how many people it has, and
[Send by email](plugin-miazsendmail.md#send-to) lists each of them by name.
Deleting the sender's details deletes its people too; the confirmation says how
many.

## Find their documents {#documents}

**Show documents**, in the menu of a contact, lists every document sent by or to
them, whatever the filters were showing. The number on a card counts only the
documents on screen, so it can be smaller.

The page of a [project](howto-projects.md#contacts) lists the contacts of its
documents, with a button to write to them.

## Import and export {#vcard}

In **Manage contacts…**, **Import** reads contacts from a vCard file; **Export**
writes them to one, for your address book or phone. Export writes each person as a
card of their own, with the company in its organisation field.

When an imported file holds several cards for one sender, all of them are kept.
A card is taken as the sender's own when it is marked as an organisation, when
its name is the company name it gives, when its name is the sender's name in
MiAZ, or when it is the sender's card already; every other card is one of its
people. A card without a MiAZ key joins the sender whose name is in its
organisation field. A person you already have, by the same name or the same
vCard UID, is updated, so importing a file twice adds no one. The file chooser opens in the folder you chose last in any MiAZ file chooser; the first time, in your Downloads folder.
