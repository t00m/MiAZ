"""The documents read as exchanges: grouping, ordering and sides."""

from MiAZ.backend.conversation import (
    Message, concept_key, conversations, exchanges, home_party, is_outgoing, owner_of)
from MiAZ.backend.util import UNKNOWN_DATE


def msg(date, sentby, sentto, concept):
    return Message(date=date, sentby=sentby, sentto=sentto, concept=concept)


def test_concept_key_ignores_case_and_underscores():
    assert concept_key('Car_Insurance') == concept_key('CAR INSURANCE ')


def test_the_first_word_decides_the_matter():
    assert concept_key('Payslip_2021') == concept_key('PAYSLIP 2024') == 'PAYSLIP'
    assert concept_key('AB1234_Liability') == concept_key('AB1234') == 'AB1234'
    assert concept_key('') == concept_key('__') == ''


def test_a_label_before_a_number_takes_the_number_with_it():
    assert concept_key('RNR_12345_67890') == 'RNR 12345'
    assert concept_key('RNR_12345') != concept_key('RNR_54321')
    assert concept_key('RIB XX001234567890') == 'RIB XX001234567890'
    # A number that is not a reference is not taken.
    assert concept_key('Garden 7 Invoice') == 'GARDEN'
    # The first word is already the reference.
    assert concept_key('1234567890 9876543210') == '1234567890'


def test_a_date_is_not_a_reference():
    for date in ('2023', '202411', '20241103', '20232025', 'OCT2022', 'März2022', '03.11.2024'):
        assert concept_key(f'Transactions_{date}_PDF') == 'TRANSACTIONS', date
    # Eight digits that are no date are a number.
    assert concept_key('RNR 20249999') == 'RNR 20249999'


def test_a_conversation_is_named_as_its_newest_document_writes_it():
    same = conversations([msg('20240101', 'ME', 'A', 'WATER_DAMAGE'),
                          msg('20240201', 'A', 'ME', 'Water_damage')])
    assert [c.title for c in same] == ['Water damage']
    several = conversations([msg('20240101', 'ME', 'A', 'CNR_12345_Water'),
                             msg('20240201', 'A', 'ME', 'Cnr_12345_Sewage')])
    assert [c.title for c in several] == ['Cnr 12345']


def test_owner_is_the_party_on_most_documents():
    messages = [msg('20240101', 'ME', 'BANK', 'x'),
                msg('20240102', 'INSURER', 'ME', 'y'),
                msg('20240103', 'BANK', 'ME', 'x')]
    assert owner_of(messages) == 'ME'


def test_owner_tie_is_stable():
    messages = [msg('20240101', 'B', 'A', 'x')]
    assert owner_of(messages) == 'A'
    assert owner_of([]) is None


def test_outgoing_is_what_the_owner_sent():
    sent = msg('20240101', 'ME', 'BANK', 'x')
    received = msg('20240102', 'BANK', 'ME', 'x')
    assert is_outgoing(sent, 'ME') is True
    assert is_outgoing(received, 'ME') is False
    assert is_outgoing(sent, None) is False


def test_conversations_group_by_concept_and_read_oldest_first():
    messages = [msg('20240301', 'BANK', 'ME', 'Loan'),
                msg('20240101', 'ME', 'BANK', 'loan'),
                msg('20240201', 'ME', 'INSURER', 'Car_Insurance')]
    result = conversations(messages)
    assert [c.title for c in result] == ['Loan', 'Car Insurance']
    loan = result[0]
    assert [m.date for m in loan.messages] == ['20240101', '20240301']
    assert loan.first_date == '20240101'
    assert loan.last_date == '20240301'
    assert loan.parties == ['ME', 'BANK']


def test_conversations_newest_activity_first():
    messages = [msg('20200101', 'ME', 'A', 'old'),
                msg('20250101', 'ME', 'B', 'new')]
    assert [c.key for c in conversations(messages)] == ['NEW', 'OLD']


def test_undated_conversations_go_last():
    messages = [msg(UNKNOWN_DATE, 'ME', 'A', 'undated'),
                msg('20200101', 'ME', 'B', 'dated')]
    assert [c.key for c in conversations(messages)] == ['DATED', 'UNDATED']


def test_a_conversation_reads_newest_first_with_undated_ones_at_the_end():
    convo = conversations([msg('20240101', 'ME', 'A', 'x'),
                           msg(UNKNOWN_DATE, 'A', 'ME', 'x'),
                           msg('20250101', 'A', 'ME', 'x')])[0]
    assert [m.date for m in convo.newest_first()] == ['20250101', '20240101', UNKNOWN_DATE]


def test_one_undated_document_does_not_send_a_conversation_to_the_end():
    result = conversations([msg('20250101', 'ME', 'A', 'recent'),
                            msg(UNKNOWN_DATE, 'A', 'ME', 'recent'),
                            msg('20200101', 'ME', 'A', 'old')])
    assert [c.key for c in result] == ['RECENT', 'OLD']
    assert result[0].last_date == '20250101'


def test_exchanges_drop_single_documents():
    messages = [msg('20200101', 'ME', 'A', 'alone'),
                msg('20200102', 'ME', 'B', 'pair'),
                msg('20200103', 'B', 'ME', 'pair')]
    assert [c.key for c in exchanges(conversations(messages))] == ['PAIR']


def test_home_party_is_the_owner_when_present():
    convo = conversations([msg('20200101', 'BANK', 'ME', 'x'),
                           msg('20200102', 'ME', 'BANK', 'x')])[0]
    assert home_party(convo, 'ME') == 'ME'


def test_home_party_falls_back_to_who_received_most():
    convo = conversations([msg('20200101', 'LAB', 'KID', 'x'),
                           msg('20200102', 'LAB', 'KID', 'x'),
                           msg('20200103', 'DOC', 'LAB', 'x')])[0]
    assert home_party(convo, 'ME') == 'KID'
