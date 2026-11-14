#!/usr/bin/python3

"""The repository health report: what it finds and how it ranks it.

Pure Python. Reading the repository is the caller's job, so every check here
takes data already gathered.
"""

from MiAZ.backend.doctor import (
    NOTE, PROBLEM, WARNING, build_report, check_dates, check_names, check_vocabulary,
    is_healthy, suggest_keep, summarise, explain_keep, REASON_ALPHABETICAL,
    REASON_BAD_NAME, REASON_NO_NOTES, REASON_NUMBERED_COPY, REASON_UNKNOWN_VALUE)


def name(date='20260101', country='ES', group='FIN', sentby='BANKX',
         purpose='INV', concept='rent', sentto='JOHNDOE'):
    return f"{date}-{country}-{group}-{sentby}-{purpose}-{concept}-{sentto}.pdf"


VOCABULARY = {
    'Country': {'ES': 'Spain'},
    'Group': {'FIN': 'Finance'},
    'SentBy': {'BANKX': 'Bank X'},
    'Purpose': {'INV': 'Invoice'},
    'SentTo': {'JOHNDOE': 'John Doe'},
}


def test_a_healthy_repository_reports_nothing():
    report = build_report([name()], VOCABULARY)
    assert report == []
    assert is_healthy(report) is True


def test_a_name_that_is_not_seven_fields_is_a_problem():
    assert check_names(['holiday.pdf']) == ['holiday.pdf']
    assert check_names([name()]) == []


def test_an_empty_field_is_not_a_valid_name():
    assert check_names(['20260101-ES-FIN--INV-rent-JOHNDOE.pdf']) != []


def test_a_name_whose_date_is_not_a_date_has_its_own_finding():
    """Seven fields and a bad date is not "not named in seven fields": the
    user counts seven and is told otherwise."""
    assert check_names([name(date='20261301')]) == []
    assert check_dates([name(date='20261301')]) == [name(date='20261301')]
    assert check_dates([name(date='99991231')]) == [], 'the unknown date is a date'
    assert check_dates(['holiday.pdf']) == [], 'a bad shape is the names finding'
    report = build_report([name(date='20261301')], VOCABULARY)
    assert [(f.check, f.severity) for f in report] == [('dates', PROBLEM)]
    assert report[0].documents == [name(date='20261301')]


def test_every_title_and_hint_is_extracted_for_translation():
    """The plugin translates them with _(), which only finds what xgettext
    extracted: every literal has to sit inside N_()."""
    import ast
    import inspect
    from MiAZ.backend import doctor
    tree = ast.parse(inspect.getsource(doctor.build_report))
    for call in ast.walk(tree):
        if isinstance(call, ast.Call) and getattr(call.func, 'id', '') == 'Finding':
            for argument in call.args[2:]:
                if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
                    raise AssertionError(f'not marked with N_(): {argument.value!r}')
            hint = call.args[4] if len(call.args) > 4 else None
            assert hint is None or getattr(getattr(hint, 'func', None), 'id', '') == 'N_'


def test_unknown_codes_are_reported_per_field():
    found = check_vocabulary([name(sentby='STRANGER')], VOCABULARY)
    assert ('SentBy', 'STRANGER', 1) in found['unknown']


def test_findings_are_ordered_worst_first():
    documents = [name(sentby='STRANGER'), 'holiday.pdf']
    vocab = dict(VOCABULARY, Group={'FIN': 'FIN', 'GONE': 'Retired'})
    report = build_report(documents, vocab, duplicates=[['a.pdf', 'b.pdf']],
                          empty=['void.pdf'], unreadable=['locked.pdf'])
    severities = [finding.severity for finding in report]
    assert severities == sorted(
        severities, key=lambda s: (PROBLEM, WARNING, NOTE).index(s))
    assert severities[0] == PROBLEM
    assert severities[-1] == NOTE


def test_a_check_with_nothing_to_say_is_left_out():
    """A report is what needs attention, not a list of things that are fine."""
    report = build_report([name()], VOCABULARY, duplicates=[['a.pdf', 'b.pdf']])
    assert [finding.check for finding in report] == ['duplicates']


def test_every_kind_of_trouble_is_counted():
    documents = [name(sentby='STRANGER'), 'holiday.pdf']
    vocab = dict(VOCABULARY, Group={'FIN': 'FIN', 'GONE': 'Retired'})
    report = build_report(documents, vocab, duplicates=[['a.pdf', 'b.pdf']],
                          empty=['void.pdf'], unreadable=['locked.pdf'])
    checks = {finding.check: finding for finding in report}
    assert set(checks) == {'unreadable', 'names', 'unknown-codes',
                           'empty', 'duplicates', 'undescribed-codes',
                           'unused-codes'}
    assert checks['duplicates'].count == 1
    assert checks['undescribed-codes'].count == 1, 'FIN describes nothing'
    # GONE was retired, and BANKX stopped being used the moment the only
    # document that had it was filed under STRANGER instead.
    unused = {code for _field, code, _count in checks['unused-codes'].items}
    assert unused == {'GONE', 'BANKX'}
    assert summarise(report) == {PROBLEM: 3, WARNING: 3, NOTE: 1}


def test_every_finding_carries_a_hint():
    report = build_report(['holiday.pdf'], VOCABULARY)
    assert all(finding.hint for finding in report)
    assert all(finding.summary for finding in report)


def test_a_finding_names_the_documents_it_is_about():
    """The report has to be actionable: the view is narrowed to these."""
    documents = [name(sentby='STRANGER'), 'holiday.pdf', name()]
    report = build_report(documents, VOCABULARY,
                          duplicates=[['a.pdf', 'b.pdf']], empty=['void.pdf'])
    checks = {finding.check: finding for finding in report}
    assert checks['names'].documents == ['holiday.pdf']
    assert checks['empty'].documents == ['void.pdf']
    assert checks['duplicates'].documents == ['a.pdf', 'b.pdf']
    # A value the vocabulary does not know points at the documents using it.
    assert checks['unknown-codes'].documents == [name(sentby='STRANGER')]


def test_a_vocabulary_value_nothing_uses_points_at_no_document():
    """There is nothing to show, so the report must not offer to show it."""
    vocab = dict(VOCABULARY, Group={'FIN': 'Finance', 'GONE': 'Retired'})
    report = build_report([name()], vocab)
    checks = {finding.check: finding for finding in report}
    assert checks['unused-codes'].count == 1
    assert checks['unused-codes'].documents == []


def test_the_same_document_is_not_listed_twice_for_one_finding():
    """Two undescribed values on one document is still one document."""
    vocab = dict(VOCABULARY, Group={'FIN': 'FIN'}, SentBy={'BANKX': 'BANKX'})
    report = build_report([name()], vocab)
    checks = {finding.check: finding for finding in report}
    assert checks['undescribed-codes'].count == 2, 'two values are undescribed'
    assert checks['undescribed-codes'].documents == [name()], 'one document'


def test_a_skipped_duplicate_check_is_reported_not_hidden():
    """A report that did not look must not read as a report that found nothing.

    build_report drops every finding with no items, so the note has to carry
    one or it disappears exactly where it matters.
    """
    report = build_report([name()], VOCABULARY, duplicates_checked=False)

    checks = {finding.check for finding in report}
    assert 'duplicates-skipped' in checks
    assert 'duplicates' not in checks


def test_the_skip_note_is_only_a_note():
    """Not looking is not a problem with the repository."""
    report = build_report([name()], VOCABULARY, duplicates_checked=False)

    skipped = [f for f in report if f.check == 'duplicates-skipped'][0]
    assert skipped.severity == NOTE


def test_a_checked_report_has_no_skip_note():
    report = build_report([name()], VOCABULARY, duplicates=[['a.pdf', 'b.pdf']])

    checks = {finding.check for finding in report}
    assert 'duplicates-skipped' not in checks
    assert 'duplicates' in checks


def test_a_checked_report_that_found_nothing_stays_silent():
    """Checked and clean says nothing, which is the whole point of the report."""
    report = build_report([name()], VOCABULARY, duplicates=[])

    checks = {finding.check for finding in report}
    assert 'duplicates-skipped' not in checks
    assert 'duplicates' not in checks


def test_a_copy_miaz_can_file_is_kept_before_one_it_cannot():
    good = name(concept='rent_2')
    bad = name(country='XX')
    assert suggest_keep([bad, good], flagged={bad}) == good


def test_a_copy_with_notes_is_kept_before_one_without():
    short, noted = name(concept='a'), name(concept='rent')
    assert suggest_keep([short, noted], preferred={noted}) == noted


def test_the_original_is_kept_before_a_numbered_copy():
    original, copy = name(concept='rent'), name(concept='rent_2')
    assert suggest_keep([copy, original]) == original


def test_the_suggestion_does_not_depend_on_the_scan_order():
    one, two = name(sentto='AAA'), name(sentto='BBB')
    assert suggest_keep([one, two]) == suggest_keep([two, one]) == one


def test_every_duplicate_group_comes_with_a_suggestion():
    original, copy = name(concept='rent'), name(concept='rent_2')
    unknown = name(sentby='NOBODY')
    other = name(concept='tax')
    groups = [[copy, original], [other, unknown]]
    report = build_report([original, copy, unknown, other], VOCABULARY,
                          duplicates=groups)
    finding = [f for f in report if f.check == 'duplicates'][0]
    assert finding.keep == [original, other]


def test_only_the_duplicates_finding_carries_suggestions():
    report = build_report(['bad.pdf'], VOCABULARY, empty=['bad.pdf'])
    assert all(finding.keep == [] for finding in report)


def test_a_short_name_is_not_preferred_over_a_descriptive_one():
    printout = name(concept='Druckansicht')
    statement = name(concept='Annual_statement_2022')
    assert suggest_keep([printout, statement]) == statement


def test_a_concept_ending_in_a_number_is_not_a_numbered_copy_by_itself():
    statement = name(concept='Annual_statement_2022')
    assert suggest_keep([name(concept='zzz'), statement]) == statement


def test_the_reason_is_the_rule_that_decided():
    original, copy = name(concept='rent'), name(concept='rent_2')
    unknown, broken = name(sentby='NOBODY'), 'scan.pdf'
    group = [original, copy, unknown, broken]
    reasons = explain_keep(group, original, bad_names={broken},
                           unknown={unknown})
    assert reasons == {copy: REASON_NUMBERED_COPY,
                       unknown: REASON_UNKNOWN_VALUE,
                       broken: REASON_BAD_NAME}


def test_notes_and_the_alphabet_are_named_as_reasons():
    noted, plain, other = name(concept='b'), name(concept='a'), name(concept='c')
    assert explain_keep([noted, plain], noted, preferred={noted}) == {
        plain: REASON_NO_NOTES}
    assert explain_keep([plain, other], plain) == {other: REASON_ALPHABETICAL}


def test_every_duplicate_group_comes_with_its_reasons():
    original, copy = name(concept='rent'), name(concept='rent_2')
    report = build_report([original, copy], VOCABULARY, duplicates=[[copy, original]])
    finding = [f for f in report if f.check == 'duplicates'][0]
    assert finding.reasons == [{copy: REASON_NUMBERED_COPY}]
