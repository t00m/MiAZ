#!/usr/bin/python3

"""The rename journal: what a plugin turned off replays when it comes back."""

from MiAZ.backend.renames import MAX_ENTRIES, RenameJournal


def test_renames_are_recorded_in_order_with_a_position(tmp_path):
    journal = RenameJournal(str(tmp_path))
    assert journal.position() == 0
    journal.append('/repo/a.pdf', '/repo/b.pdf')
    journal.append('/repo/b.pdf', '/repo/c.pdf')
    assert journal.position() == 2
    assert journal.since(0) == [('a.pdf', 'b.pdf'), ('b.pdf', 'c.pdf')]
    assert journal.since(1) == [('b.pdf', 'c.pdf')]
    assert journal.since(2) == []


def test_a_rename_to_the_same_name_is_not_recorded(tmp_path):
    journal = RenameJournal(str(tmp_path))
    journal.append('a.pdf', 'a.pdf')
    assert journal.position() == 0


def test_the_journal_keeps_the_newest_entries(tmp_path, monkeypatch):
    from MiAZ.backend import renames
    monkeypatch.setattr(renames, 'MAX_ENTRIES', 3)
    journal = RenameJournal(str(tmp_path))
    for number in range(5):
        journal.append(f'{number}.pdf', f'{number}x.pdf')
    assert journal.position() == 5
    assert journal.since(0) == [('2.pdf', '2x.pdf'), ('3.pdf', '3x.pdf'), ('4.pdf', '4x.pdf')]


def test_an_unreadable_journal_starts_again(tmp_path):
    (tmp_path / 'renames.json').write_text('{ broken')
    journal = RenameJournal(str(tmp_path))
    assert journal.since(0) == []
    journal.append('a.pdf', 'b.pdf')
    assert journal.since(0) == [('a.pdf', 'b.pdf')]


def test_a_repository_records_every_rename(miaz_env, make_repo, tmp_path):
    """Whichever frontend renames, the repository writes it down."""
    from MiAZ.frontend.console.app import MiAZConsoleApp
    assert MAX_ENTRIES > 1000
    repo = make_repo('Journal', ['20260101-ES-FIN-BANKX-INV-RENT-JOHNDOE.pdf'])
    app = MiAZConsoleApp(miaz_env)
    repository = app.get_service('repo')
    repository.use(path=str(repo))
    repository.load()
    util = app.get_service('util')
    source = f'{repo}/20260101-ES-FIN-BANKX-INV-RENT-JOHNDOE.pdf'
    target = f'{repo}/20260101-ES-FIN-BANKX-INV-FLAT-JOHNDOE.pdf'
    util.filename_rename(source, target)
    assert repository.rename_journal().since(0) == [
        ('20260101-ES-FIN-BANKX-INV-RENT-JOHNDOE.pdf',
         '20260101-ES-FIN-BANKX-INV-FLAT-JOHNDOE.pdf')]
