# SPDX-License-Identifier: GPL-3.0-or-later

import threading
from dataclasses import replace
from datetime import date
from decimal import Decimal
from gettext import gettext as _

from gi.repository import Adw, GLib, GObject, Gtk

from .core.money import (MAX_MINOR, ParseError, convert, format_decimal,
                         format_money, parse_decimal, parse_money,
                         rate_from_amounts, to_entry)
from .core.splits import (CATEGORIES, EQUAL, EXACT, PERCENT, SHARES, Expense,
                          allocate, check_split, default_split,
                          shares_in_expense_currency)
from .widgets import CATEGORY_NAMES, CurrencyChoice, format_date, set_error


class ShareRow(Adw.ActionRow):
    """One person in the split: a checkbox, their part, and an entry."""

    def __init__(self, dialog, person):
        super().__init__()
        self.set_use_markup(False)
        self.set_title(person.name)
        self.person = person
        self.check = Gtk.CheckButton(valign=Gtk.Align.CENTER)
        self.entry = Gtk.Entry(
            width_chars=7, max_width_chars=7, xalign=1,
            valign=Gtk.Align.CENTER, input_purpose=Gtk.InputPurpose.NUMBER)
        self.entry.update_property(
            [Gtk.AccessibleProperty.LABEL],
            # Translators: the number that decides a person's part of an expense
            [_("Part of {name}").format(name=person.name)])
        self.amount = Gtk.Label(css_classes=["numeric"])
        self.add_prefix(self.check)
        self.add_suffix(self.amount)
        self.add_suffix(self.entry)
        self.set_activatable_widget(self.check)
        self.check.connect("toggled", dialog.on_person_toggled, self)
        self.entry.connect("changed", dialog.on_weight_edited)


@Gtk.Template(resource_path="/io/github/woidboy/TripPurse/ui/expense_dialog.ui")
class ExpenseDialog(Adw.Dialog):
    __gtype_name__ = "ExpenseDialog"
    _busy = True  # the template already emits notifications
    __gsignals__ = {
        "saved": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
        "deleted": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
    }

    save_button = Gtk.Template.Child()
    amount_row = Gtk.Template.Child()
    currency_row = Gtk.Template.Child()
    rate_row = Gtk.Template.Child()
    converted_row = Gtk.Template.Child()
    rate_group = Gtk.Template.Child()
    rate_label = Gtk.Template.Child()
    title_row = Gtk.Template.Child()
    category_row = Gtk.Template.Child()
    payer_row = Gtk.Template.Child()
    date_button = Gtk.Template.Child()
    date_popover = Gtk.Template.Child()
    calendar = Gtk.Template.Child()
    note_row = Gtk.Template.Child()
    split_group = Gtk.Template.Child()
    mode_group = Gtk.Template.Child()
    status_label = Gtk.Template.Child()
    delete_group = Gtk.Template.Child()

    def __init__(self, trip, rates, expense=None, recent=()):
        super().__init__(title=_("Edit Expense") if expense else _("New Expense"))
        self.trip = trip
        self.rates = rates
        self.expense = expense
        # While set, change handlers ignore what the code itself changes.
        self._busy = True
        self._rate = Decimal(1)
        self._rate_is_manual = expense is not None
        self._automatic = expense.automatic if expense else True
        self._closed = False
        self.connect("closed", self._on_closed)

        self.currencies = CurrencyChoice(
            self.currency_row, [*recent, trip.currency])
        self.category_row.set_model(Gtk.StringList.new(
            [CATEGORY_NAMES[c] for c in CATEGORIES]))
        self.payer_row.set_model(Gtk.StringList.new([p.name for p in trip.people]))
        self.converted_row.set_title(
            _("Amount in {currency}").format(currency=trip.currency))
        self.rows = [ShareRow(self, p) for p in trip.people]
        for row in self.rows:
            self.split_group.add(row)
        # set_date() may emit several notifications, so it goes first.
        self._day = expense.date if expense else date.today().isoformat()
        self._show_date()
        if expense:
            self._load(expense)
        else:
            self._load_defaults(recent)
        self._busy = False
        self._currency_updated()
        self._refresh()

    def _load(self, expense):
        self.currencies.code = expense.currency
        self.amount_row.set_text(to_entry(expense.amount, expense.currency))
        self._rate = expense.rate
        self.title_row.set_text(expense.title)
        self.note_row.set_text(expense.note)
        self.category_row.set_selected(CATEGORIES.index(expense.category))
        self.payer_row.set_selected(
            [p.id for p in self.trip.people].index(expense.payer))
        self._show_split(expense.mode, expense.weights, expense.currency)
        self.delete_group.set_visible(True)

    def _load_defaults(self, recent):
        self.currencies.code = recent[0] if recent else self.trip.currency
        self._show_split(*default_split(
            self.trip, self.category, [p.id for p in self.trip.people]))

    # Reading the form

    @property
    def category(self):
        return CATEGORIES[self.category_row.get_selected()]

    @property
    def mode(self):
        return self.mode_group.get_active_name()

    @property
    def amount(self):
        try:
            return parse_money(self.amount_row.get_text(), self.currencies.code)
        except ParseError:
            return 0

    @property
    def is_foreign(self):
        return self.currencies.code != self.trip.currency

    def _weight(self, row):
        """The number entered for a person, or None if it is not a number."""
        if self.mode == EQUAL:
            return Decimal(1)
        text = row.entry.get_text()
        try:
            if self.mode == EXACT:
                return Decimal(parse_money(text or "0", self.currencies.code))
            return parse_decimal(text or "0")
        except ParseError:
            return None

    def _draft(self):
        """Return (expense, problem); one of them is None."""
        amount = self.amount
        if not amount:
            if self.amount_row.get_text().strip():
                return None, _("Enter a valid amount")
            return None, _("Enter an amount")
        if self.is_foreign and (
                not self._rate or not 0 < self._converted(amount) <= MAX_MINOR):
            return None, _("Enter an exchange rate")
        weights = {r.person.id: self._weight(r)
                   for r in self.rows if r.check.get_active()}
        if None in weights.values():
            return None, _("One of the parts is not a valid number")
        base = self.expense or Expense(0, 0, "", Decimal(1), "")
        expense = replace(
            base, payer=self.trip.people[self.payer_row.get_selected()].id,
            amount=amount, currency=self.currencies.code,
            rate=self._rate if self.is_foreign else Decimal(1),
            date=self._day, title=self.title_row.get_text().strip(),
            category=self.category, note=self.note_row.get_text().strip(),
            mode=self.mode, weights=weights, automatic=self._automatic)
        problem = check_split(expense)
        if problem is None:
            return expense, None
        kind, difference = problem
        if kind == "percent":
            number = format_decimal(abs(difference))
            text = (_("{number}% left to assign") if difference > 0
                    else _("{number}% too much"))
            return None, text.format(number=number)
        if kind == "exact":
            number = format_money(abs(difference), expense.currency)
            text = (_("{amount} left to assign") if difference > 0
                    else _("{amount} too much"))
            return None, text.format(amount=number)
        if kind == "nobody":
            return None, _("Choose who this was for")
        return None, _("At least one ratio must be above zero")

    def _converted(self, amount):
        return convert(amount, self.currencies.code, self.trip.currency, self._rate)

    # Showing things

    def _refresh(self):
        expense, problem = self._draft()
        parts = shares_in_expense_currency(expense) if expense else {}
        for row in self.rows:
            active = row.check.get_active()
            row.entry.set_visible(self.mode != EQUAL)
            row.entry.set_sensitive(active)
            set_error(row.entry, active and self._weight(row) is None)
            part = parts.get(row.person.id)
            # Exact amounts are already in the entry.
            row.amount.set_visible(self.mode != EXACT)
            row.amount.set_label(
                "" if part is None else format_money(part, expense.currency))
        set_error(self.amount_row,
                  bool(self.amount_row.get_text().strip()) and not self.amount)
        self.save_button.set_sensitive(expense is not None)
        self.status_label.set_label(problem or "")
        self.status_label.set_visible(bool(problem))

    def _show_split(self, mode, weights, currency=None):
        was_busy, self._busy = self._busy, True
        self.mode_group.set_active_name(mode)
        for row in self.rows:
            weight = weights.get(row.person.id)
            row.check.set_active(weight is not None)
            if mode == EXACT:
                text = to_entry(int(weight or 0), currency or self.currencies.code)
            elif mode == PERCENT:
                text = format_decimal(weight or 0)
            else:
                text = format_decimal(
                    weight if weight is not None and mode == SHARES
                    else row.person.ratio)
            row.entry.set_text(text)
        self._busy = was_busy

    def _show_date(self):
        day = date.fromisoformat(self._day)
        self.calendar.set_date(
            GLib.DateTime.new_local(day.year, day.month, day.day, 12, 0, 0))
        self.date_button.set_label(format_date(self._day))

    def _set_text(self, row, text):
        was_busy, self._busy = self._busy, True
        row.set_text(text)
        self._busy = was_busy

    # Exchange rates

    def _currency_updated(self):
        for widget in (self.rate_row, self.converted_row, self.rate_group):
            widget.set_visible(self.is_foreign)
        if not self.is_foreign:
            return
        self.rate_row.set_title(_("Exchange Rate: 1 {foreign} in {main}").format(
            foreign=self.currencies.code, main=self.trip.currency))
        if self._rate_is_manual:
            self._show_rate()
            self.rate_label.set_label(_("This rate is saved with the expense"))
        else:
            self._suggest_rate()

    def _suggest_rate(self):
        found = self.rates.lookup(
            self.currencies.code, self.trip.currency, self._day)
        if found:
            self._rate, day = found
            self.rate_label.set_label(
                _("Reference rate of the European Central Bank from {date}. "
                  "You can change it, or enter what your card charged.")
                .format(date=format_date(day)))
        else:
            self._rate = Decimal(0)
            self.rate_label.set_label(
                _("The European Central Bank has no rate for this currency. "
                  "Enter the rate, or what your card charged.")
                if self.rates.days else
                _("Enter the rate, or what your card charged."))
        self._show_rate()
        if not self.rates.fresh:
            self._download_rates()

    def _download_rates(self):
        if getattr(self, "_downloading", False) or self._closed:
            return
        self._downloading = True
        if not self._rate:
            self.rate_label.set_label(_("Looking up the exchange rate…"))

        def work():
            try:
                self.rates.update()
                failed = False
            except Exception as error:  # offline, or an unexpected answer
                print(f"Could not download exchange rates: {error}")
                failed = True
            GLib.idle_add(done, failed)

        def done(failed):
            if self._closed or self._rate_is_manual or not self.is_foreign:
                pass
            elif not failed:
                self._suggest_rate()
                self._refresh()
            elif not self._rate:
                self.rate_label.set_label(
                    _("No exchange rate available right now. "
                      "Enter the rate, or what your card charged."))
            return GLib.SOURCE_REMOVE

        threading.Thread(target=work, daemon=True).start()

    def _show_rate(self):
        self._set_text(self.rate_row,
                       format_decimal(self._rate) if self._rate else "")
        self._show_converted()

    def _show_converted(self):
        amount = self.amount
        self._set_text(
            self.converted_row,
            to_entry(self._converted(amount), self.trip.currency)
            if amount and self._rate else "")

    @Gtk.Template.Callback()
    def on_rate_changed(self, *_args):
        if self._busy:
            return
        text = self.rate_row.get_text()
        try:
            self._rate = parse_decimal(text)
        except ParseError:
            self._rate = Decimal(0)
        set_error(self.rate_row, bool(text.strip()) and not self._rate)
        set_error(self.converted_row, False)
        self._rate_is_manual = True
        self._show_converted()
        self._refresh()

    @Gtk.Template.Callback()
    def on_converted_changed(self, *_args):
        if self._busy:
            return
        text, amount = self.converted_row.get_text(), self.amount
        try:
            converted = parse_money(text, self.trip.currency)
        except ParseError:
            converted = 0
        set_error(self.converted_row, bool(text.strip()) and not converted)
        set_error(self.rate_row, False)
        self._rate = (rate_from_amounts(
            amount, self.currencies.code, converted, self.trip.currency)
            if amount and converted else Decimal(0))
        self._rate_is_manual = True
        self._set_text(self.rate_row,
                       format_decimal(self._rate) if self._rate else "")
        self._refresh()

    @Gtk.Template.Callback()
    def on_currency_changed(self, *_args):
        if self._busy:
            return
        # A rate for another currency is of no use.
        self._rate_is_manual = False
        set_error(self.rate_row, False)
        set_error(self.converted_row, False)
        self._currency_updated()
        self._refresh()

    # Other fields

    @Gtk.Template.Callback()
    def on_amount_changed(self, *_args):
        if self._busy:
            return
        if self.is_foreign:
            self._show_converted()
        self._refresh()

    @Gtk.Template.Callback()
    def on_date_changed(self, *_args):
        if self._busy:
            return
        self._day = self.calendar.get_date().format("%Y-%m-%d")
        self.date_button.set_label(format_date(self._day))
        if self.is_foreign and not self._rate_is_manual:
            self._suggest_rate()
        self._refresh()

    @Gtk.Template.Callback()
    def on_category_changed(self, *_args):
        if self._busy:
            return
        if self._automatic:
            self._show_split(*default_split(self.trip, self.category, [
                r.person.id for r in self.rows if r.check.get_active()]))
        self._refresh()

    # The split

    def on_person_toggled(self, _check, row):
        if self._busy:
            return
        # Joining someone with a ratio turns an untouched equal split into
        # one by ratio. The numbers of the others stay as they are.
        if (self._automatic and self.mode == EQUAL and row.check.get_active()
                and row.person.ratio != 1
                and self.trip.uses_ratio(self.category)):
            weights = {r.person.id: Decimal(1) for r in self.rows
                       if r.check.get_active()}
            weights[row.person.id] = row.person.ratio
            self._show_split(SHARES, weights)
        self._refresh()

    def on_weight_edited(self, _entry):
        if self._busy:
            return
        self._automatic = False
        self._refresh()

    @Gtk.Template.Callback()
    def on_mode_changed(self, *_args):
        if self._busy:
            return
        self._automatic = False
        mode = self.mode
        included = [r.person for r in self.rows if r.check.get_active()]
        weights = {p.id: p.ratio for p in included}
        if included and mode in (PERCENT, EXACT):
            # Start from an even division that already adds up.
            equal = dict.fromkeys(weights, 1)
            total = 10000 if mode == PERCENT else self.amount
            weights = {p: Decimal(part) / (100 if mode == PERCENT else 1)
                       for p, part in allocate(total, equal).items()}
        self._show_split(mode, weights)
        self._refresh()

    # Closing

    def _on_closed(self, *_args):
        self._closed = True

    @Gtk.Template.Callback()
    def on_cancel(self, *_args):
        self.close()

    @Gtk.Template.Callback()
    def on_save(self, *_args):
        expense, _problem = self._draft()
        if expense:
            self.emit("saved", expense)
            self.close()

    @Gtk.Template.Callback()
    def on_delete(self, *_args):
        self.emit("deleted", self.expense)
        self.close()
