#!/usr/bin/python3

"""A document told in words, from its seven fields and its neighbours."""

from MiAZ.backend.models import MiAZItem
from MiAZ.backend.narrative import CONCEPT, SENDER, Matters, describe


def doc(date, sender, purpose, concept, recipient, group='Insurance', country='Germany'):
    return MiAZItem(id=f'{date}-DE-INS-{sender}-{purpose}-{concept}-{recipient}.pdf',
                    date=date, country='DE', country_dsc=country, group='INS', group_dsc=group,
                    sentby_id=sender, sentby_dsc=sender.title(), purpose=purpose[:3].upper(),
                    purpose_dsc=purpose, subtitle=concept, sentto_id=recipient,
                    sentto_dsc=recipient.title())


CLAIM = doc('20250612', 'JOHN', 'Claim', 'Water damage', 'ACME')
LETTER = doc('20250620', 'ACME', 'Letter', 'water_damage', 'JOHN')
LAST = doc('20250918', 'ACME', 'Certificate', 'Water damage', 'JOHN')
ALONE = doc('20250101', 'ACME', 'Contract', 'Home', 'JOHN')
MATTERS = Matters([LAST, ALONE, LETTER, CLAIM])


def test_the_text_uses_every_field():
    text = describe(LETTER, MATTERS)
    for value in ('20 June 2025', 'Germany', 'Insurance', 'Acme', 'letter',
                  'water damage', 'John'):
        assert value in text, value


def test_a_document_is_placed_after_the_one_before_it():
    assert describe(LETTER, MATTERS) == (
        'On 20 June 2025, Acme sent John this letter about “water damage”. '
        'It is filed under Insurance, Germany. '
        'It came 8 days after the claim from John, as document 2 of 3 on this matter.')


def test_the_first_document_says_how_far_the_matter_goes():
    assert describe(CLAIM, MATTERS).endswith(
        'It is the first of 3 documents on this matter, the last from 18 September 2025.')


def test_long_gaps_are_told_in_months_and_years():
    assert 'It came 3 months after the letter from Acme' in describe(LAST, MATTERS)
    late = doc('20280101', 'ACME', 'Letter', 'Home', 'JOHN')
    assert 'It came 3 years after the contract' in describe(late, Matters([ALONE, late]))


def test_a_matter_is_the_one_conversations_shows():
    other = doc('20250620', 'ACME', 'Letter', 'Water_bill', 'JOHN')
    assert 'as document 2 of 2 on this matter' in describe(other, Matters([CLAIM, other]))


def test_the_same_day_is_not_zero_days():
    twin = doc('20250612', 'JOHN', 'Letter', 'Water damage', 'BANK')
    text = describe(twin, Matters([CLAIM, twin]))
    assert 'It has the same date as the claim from John' in text


def test_a_document_alone_says_so():
    assert describe(ALONE, MATTERS).endswith('No other document is about this.')


def test_without_a_date_nothing_is_said_about_the_order():
    undated = doc('99991231', 'ACME', 'Letter', 'Home', 'JOHN')
    text = describe(undated, Matters([ALONE, undated]))
    assert '9999' not in text
    assert text.startswith('Acme sent John this letter about “Home”, with no known date.')
    assert text.endswith('It is one of 2 documents on this matter.')
    # And the dated one does not name an unknown date as the last.
    assert describe(ALONE, Matters([ALONE, undated])).endswith(
        'It is the first of 2 documents on this matter.')


def test_sender_and_recipient_can_be_the_same():
    own = doc('20250101', 'JOHN', 'Certificate', 'Diving', 'JOHN')
    assert describe(own, Matters([own])).startswith(
        'On 1 January 2025, John kept this certificate about “Diving”.')


def test_codes_and_acronyms_keep_their_capitals():
    item = doc('20250101', 'ACME', 'SEPA Transfer', 'Home', 'JOHN')
    assert 'this SEPA transfer about' in describe(item, Matters([item]))


def test_a_missing_description_falls_back_to_the_key():
    item = MiAZItem(id='x.pdf', date='20250101', country='DE', group='INS', sentby_id='ACME',
                    purpose='INV', subtitle='Home', sentto_id='JOHN')
    assert describe(item, Matters([item])).startswith(
        'On 1 January 2025, ACME sent JOHN this INV about “Home”. It is filed under INS, DE.')


def test_a_document_outside_the_matters_is_still_told():
    assert describe(LETTER, Matters([])).endswith('It is filed under Insurance, Germany.')


def test_a_text_does_not_repeat_its_heading():
    """Under a heading with the date and the concept, or the date and the sender."""
    rest = ('It is filed under Insurance, Germany. '
            'It came 8 days after the claim from John, as document 2 of 3 on this matter.')
    assert describe(LETTER, MATTERS, heading=CONCEPT) == f'Acme sent John this letter. {rest}'
    assert describe(LETTER, MATTERS, heading=SENDER) == (
        f'Sent John this letter about “water damage”. {rest}')
    own = doc('99991231', 'JOHN', 'Certificate', 'Diving', 'JOHN')
    alone = Matters([own])
    assert describe(own, alone, heading=CONCEPT).startswith('John kept this certificate. It')
    assert describe(own, alone, heading=SENDER).startswith('Kept this certificate about “Diving”. It')
