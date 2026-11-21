#!/usr/bin/python3

"""UI: forms and views share one dialog style, messages keep theirs.

show_action and show_noop give a MiAZFormDialog: the actions are in a header
bar, Cancel on the left and neutral, the action on the right in the accent
colour. Messages stay Adw.AlertDialog, and nothing is red unless it deletes.
"""

from gi.repository import Adw, Gtk

from MiAZ.frontend.desktop.services.dialogs import MiAZFormDialog


def buttons(widget):
    found = []
    child = widget.get_first_child()
    while child is not None:
        if isinstance(child, Gtk.Button):
            found.append(child)
        found.extend(buttons(child))
        child = child.get_next_sibling()
    return found


def by_label(dialog, label):
    return next(b for b in buttons(dialog) if b.get_label() == label)


def test_a_form_has_its_actions_in_the_header_bar(miaz):
    srvdlg = miaz.service('dialogs')
    answers = []
    dialog = srvdlg.show_action(title='Form', body='Body', widget=Gtk.Label(label='x'),
                                callback=lambda d, response, data: answers.append(response))
    assert isinstance(dialog, MiAZFormDialog)
    dialog.present(miaz.widget('window'))
    miaz.pump(0.3)

    cancel = by_label(dialog, 'Cancel')
    apply = by_label(dialog, 'Apply')
    assert cancel.get_ancestor(Adw.HeaderBar) is not None
    assert apply.get_ancestor(Adw.HeaderBar) is not None
    assert 'suggested-action' in apply.get_css_classes()
    assert 'destructive-action' not in cancel.get_css_classes()

    apply.emit('clicked')
    miaz.pump(0.3)
    assert answers == ['apply']
    assert miaz.widget('window').get_visible_dialog() is None


def test_closing_a_form_answers_cancel(miaz):
    srvdlg = miaz.service('dialogs')
    answers = []
    dialog = srvdlg.show_action(title='Form', widget=Gtk.Label(label='x'),
                                callback=lambda d, response, data: answers.append(response))
    dialog.present(miaz.widget('window'))
    miaz.pump(0.3)
    dialog.close()
    miaz.pump(0.3)
    assert answers == ['cancel']


def test_a_disabled_action_does_not_answer(miaz):
    srvdlg = miaz.service('dialogs')
    answers = []
    dialog = srvdlg.show_action(title='Form', widget=Gtk.Label(label='x'),
                                callback=lambda d, response, data: answers.append(response))
    dialog.set_response_enabled('apply', False)
    dialog.present(miaz.widget('window'))
    miaz.pump(0.3)
    by_label(dialog, 'Apply').emit('clicked')
    miaz.pump(0.2)
    assert answers == []
    dialog.close()
    miaz.pump(0.3)
    assert answers == ['cancel']


def test_a_view_closes_from_its_header_bar(miaz):
    srvdlg = miaz.service('dialogs')
    answers = []
    dialog = srvdlg.show_noop(title='View', widget=Gtk.Label(label='x'),
                              callback=lambda d, response, data: answers.append(response))
    assert isinstance(dialog, MiAZFormDialog)
    dialog.present(miaz.widget('window'))
    miaz.pump(0.3)
    assert [b.get_label() for b in buttons(dialog) if b.get_label()] == []
    dialog.close()
    miaz.pump(0.3)
    assert answers == ['close']


def test_messages_stay_alerts_and_are_not_tinted(miaz):
    srvdlg = miaz.service('dialogs')
    dialog = srvdlg.show_error(title='Error', body='Body')
    miaz.pump(0.3)
    assert isinstance(dialog, Adw.AlertDialog)
    assert 'error' not in dialog.get_css_classes()
    assert dialog.get_response_appearance('close') == Adw.ResponseAppearance.DEFAULT
    dialog.close()
    miaz.pump(0.3)


def test_the_action_button_can_say_what_it_does(miaz):
    srvdlg = miaz.service('dialogs')
    dialog = srvdlg.show_action(title='Form', widget=Gtk.Label(label='x'))
    dialog.set_response_label('apply', 'Export')
    dialog.present(miaz.widget('window'))
    miaz.pump(0.3)
    assert by_label(dialog, 'Export') is not None
    dialog.close()
    miaz.pump(0.3)
