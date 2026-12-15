# SPDX-License-Identifier: GPL-3.0-or-later

from decimal import Decimal
from gettext import gettext as _

from gi.repository import Adw, GObject, Gtk

from .core.money import ParseError, format_decimal, parse_decimal
from .core.splits import CATEGORIES, Person, Trip
from .widgets import CATEGORY_NAMES, CurrencyChoice, set_error


class PersonRow(Adw.EntryRow):
    """A name with the person's ratio and a remove button."""

    def __init__(self, dialog, person):
        super().__init__(title=_("Name"), text=person.name)
        self.person = person
        self.ratio_entry = Gtk.Entry(
            text=format_decimal(person.ratio), width_chars=4, max_width_chars=4,
            xalign=1, valign=Gtk.Align.CENTER, tooltip_text=_("Ratio"),
            input_purpose=Gtk.InputPurpose.NUMBER)
        self.ratio_entry.update_property(
            [Gtk.AccessibleProperty.LABEL], [_("Ratio")])
        remove = Gtk.Button(
            icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER,
            tooltip_text=_("Remove Person"), css_classes=["flat"])
        self.add_suffix(self.ratio_entry)
        self.add_suffix(remove)
        self.connect("changed", lambda *_a: dialog.validate())
        self.connect("entry-activated", lambda *_a: dialog.add_person(focus=True))
        self.ratio_entry.connect("changed", lambda *_a: dialog.validate())
        remove.connect("clicked", lambda *_a: dialog.remove_person(self))

    @property
    def name(self):
        return self.get_text().strip()

    @property
    def ratio(self):
        try:
            ratio = parse_decimal(self.ratio_entry.get_text())
        except ParseError:
            return None
        return ratio if 0 < ratio <= 100 else None


@Gtk.Template(resource_path="/io/github/woidboy/TripPurse/ui/trip_dialog.ui")
class TripDialog(Adw.Dialog):
    __gtype_name__ = "TripDialog"
    __gsignals__ = {"saved": (GObject.SignalFlags.RUN_FIRST, None, (object,))}

    save_button = Gtk.Template.Child()
    name_row = Gtk.Template.Child()
    currency_row = Gtk.Template.Child()
    people_group = Gtk.Template.Child()
    all_categories_row = Gtk.Template.Child()
    categories_group = Gtk.Template.Child()

    def __init__(self, trip=None, currency="EUR", in_use=(), has_expenses=False):
        super().__init__(title=_("Edit Trip") if trip else _("New Trip"))
        self.trip = trip
        self.in_use = in_use
        self.rows = []
        self.currencies = CurrencyChoice(self.currency_row, [currency])
        self.currencies.code = trip.currency if trip else currency
        if has_expenses:
            self.currency_row.set_sensitive(False)
            self.currency_row.set_subtitle(
                _("Fixed once there are expenses"))
        self.category_rows = {}
        chosen = trip.ratio_categories if trip else None
        for category in CATEGORIES:
            row = Adw.SwitchRow(
                title=CATEGORY_NAMES[category],
                active=chosen is not None and category in chosen)
            self.all_categories_row.bind_property(
                "active", row, "visible",
                GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.INVERT_BOOLEAN)
            self.categories_group.add(row)
            self.category_rows[category] = row
        if chosen is None:
            for category in ("food", "drinks", "groceries"):
                self.category_rows[category].set_active(True)
        self.all_categories_row.set_active(chosen is None)
        if trip:
            self.name_row.set_text(trip.name)
            for person in trip.people:
                self.add_person(person)
        else:
            self.add_person()
            self.add_person()
        self.set_focus(self.name_row)
        self.validate()

    def add_person(self, person=None, focus=False):
        row = PersonRow(self, person or Person(""))
        # Keep the button that adds people at the end of the list.
        listbox = self.people_group.get_row(0).get_parent()
        listbox.insert(row, len(self.rows))
        self.rows.append(row)
        self.validate()
        if focus:
            row.grab_focus()

    def remove_person(self, row):
        if row.person.id in self.in_use:
            alert = Adw.AlertDialog(
                heading=_("Can’t Remove {name}").format(name=row.person.name),
                body=_("This person is part of an expense or repayment. "
                       "Change or delete those first."))
            alert.add_response("close", _("_Close"))
            alert.present(self)
            return
        self.rows.remove(row)
        row.get_parent().remove(row)
        self.validate()

    def validate(self):
        # Rows without a name are ignored, unless they belong to someone.
        filled = [r for r in self.rows if r.name or r.person.id]
        names = [r.name.casefold() for r in filled]
        valid = bool(self.name_row.get_text().strip() and filled)
        for row in self.rows:
            bad_name = row in filled and (
                not row.name or names.count(row.name.casefold()) > 1)
            set_error(row, bad_name)
            set_error(row.ratio_entry, row.ratio is None)
            if row in filled and (bad_name or row.ratio is None):
                valid = False
        self.save_button.set_sensitive(valid)
        return valid

    @Gtk.Template.Callback()
    def on_changed(self, *_args):
        self.validate()

    @Gtk.Template.Callback()
    def on_add_person(self, *_args):
        self.add_person(focus=True)

    @Gtk.Template.Callback()
    def on_cancel(self, *_args):
        self.close()

    @Gtk.Template.Callback()
    def on_save(self, *_args):
        if not self.validate():
            return
        categories = None
        if not self.all_categories_row.get_active():
            categories = tuple(
                c for c, row in self.category_rows.items() if row.get_active())
        people = [Person(row.name, Decimal(row.ratio), row.person.id)
                  for row in self.rows if row.name]
        self.emit("saved", Trip(
            self.name_row.get_text().strip(), self.currencies.code, people,
            categories, self.trip.id if self.trip else None))
        self.close()
