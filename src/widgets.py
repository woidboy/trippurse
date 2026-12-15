# SPDX-License-Identifier: GPL-3.0-or-later

"""Small helpers shared by the dialogs and the window."""

from datetime import date
from gettext import gettext as _

from gi.repository import Adw, GLib, Gtk

from .core.currencies import CURRENCIES, name

CATEGORY_NAMES = {
    "food": _("Food"), "drinks": _("Drinks"), "groceries": _("Groceries"),
    "lodging": _("Lodging"), "transport": _("Transport"),
    "activities": _("Activities"), "shopping": _("Shopping"),
    "other": _("Other"),
}


def category_icon(category):
    return f"tp-{category}-symbolic"


def format_date(iso):
    day = date.fromisoformat(iso)
    stamp = GLib.DateTime.new_local(day.year, day.month, day.day, 12, 0, 0)
    # Translators: a date such as "3 Jul 2026", see g_date_time_format()
    return stamp.format(_("%-d %b %Y"))


def text_row(title, subtitle="", **properties):
    """A row showing text typed by people, so never read as markup."""
    row = Adw.ActionRow(**properties)
    row.set_use_markup(False)
    row.set_title(title)
    row.set_subtitle(subtitle)
    return row


def set_error(widget, wrong):
    if wrong:
        widget.add_css_class("error")
    else:
        widget.remove_css_class("error")


class CurrencyChoice:
    """Fills a combo row with a searchable list of currencies."""

    def __init__(self, row, first=()):
        first = list(dict.fromkeys(first))
        self.codes = first + [c for c in CURRENCIES if c not in first]
        self.row = row
        row.set_expression(
            Gtk.PropertyExpression.new(Gtk.StringObject, None, "string"))
        row.set_enable_search(True)
        row.set_search_match_mode(Gtk.StringFilterMatchMode.SUBSTRING)
        row.set_model(Gtk.StringList.new(
            [f"{code} – {name(code)}" for code in self.codes]))

    @property
    def code(self):
        selected = self.row.get_selected()
        return self.codes[min(selected, len(self.codes) - 1)]

    @code.setter
    def code(self, code):
        self.row.set_selected(self.codes.index(code))
