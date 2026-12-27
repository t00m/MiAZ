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
3. Pick a sender or recipient and press **Add details**, or create a **New
   contact**.
4. Fill in what you know and save.

A bank account needs both the holder and the IBAN.

## People of a sender or recipient {#people}

A sender is often a company, and several people there write to you. Keep each
of them under the same sender:

1. Open the sender's details with **Edit**.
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

From a contact, **Documents of** shows every document sent by or to them,
whatever the filters were showing.

The page of a [project](howto-projects.md#contacts) lists the contacts of its
documents, with a button to write to them.

## Import and export {#vcard}

**Import** reads contacts from a vCard file; **Export** writes them to one, for
your address book or phone. Export writes each person as a card of their own, with
the company in its organisation field.

When an imported file holds several cards for one sender, all of them are kept.
A card is taken as the sender's own when it is marked as an organisation, when
its name is the company name it gives, when its name is the sender's name in
MiAZ, or when it is the sender's card already; every other card is one of its
people. A card without a MiAZ key joins the sender whose name is in its
organisation field. A person you already have, by the same name or the same
vCard UID, is updated, so importing a file twice adds no one. The file chooser opens in the folder you chose last in any MiAZ file chooser; the first time, in your Downloads folder.
