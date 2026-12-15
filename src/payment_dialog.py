# SPDX-License-Identifier: GPL-3.0-or-later

from datetime import date
from gettext import gettext as _

from gi.repository import Adw, GObject, Gtk

from .core.money import ParseError, parse_money, to_entry
from .core.splits import Payment
from .widgets import set_error


@Gtk.Template(resource_path="/io/github/woidboy/TripPurse/ui/payment_dialog.ui")
class PaymentDialog(Adw.Dialog):
    __gtype_name__ = "PaymentDialog"
    __gsignals__ = {"saved": (GObject.SignalFlags.RUN_FIRST, None, (object,))}

    _ready = False

    save_button = Gtk.Template.Child()
    sender_row = Gtk.Template.Child()
    receiver_row = Gtk.Template.Child()
    amount_row = Gtk.Template.Child()

    def __init__(self, trip, suggestion=None):
        super().__init__()
        self.trip = trip
        ids = [p.id for p in trip.people]
        names = [p.name for p in trip.people]
        self.sender_row.set_model(Gtk.StringList.new(names))
        self.receiver_row.set_model(Gtk.StringList.new(names))
        self.amount_row.set_title(
            _("Amount in {currency}").format(currency=trip.currency))
        if suggestion:
            sender, receiver, amount = suggestion
            self.sender_row.set_selected(ids.index(sender))
            self.receiver_row.set_selected(ids.index(receiver))
            self.amount_row.set_text(to_entry(amount, trip.currency))
        else:
            self.receiver_row.set_selected(min(1, len(ids) - 1))
        self._ready = True
        self.on_changed()

    def _payment(self):
        try:
            amount = parse_money(self.amount_row.get_text(), self.trip.currency)
        except ParseError:
            amount = 0
        sender = self.trip.people[self.sender_row.get_selected()].id
        receiver = self.trip.people[self.receiver_row.get_selected()].id
        set_error(self.amount_row,
                  bool(self.amount_row.get_text().strip()) and not amount)
        if not amount or sender == receiver:
            return None
        return Payment(sender, receiver, amount, date.today().isoformat())

    @Gtk.Template.Callback()
    def on_changed(self, *_args):
        if self._ready:
            self.save_button.set_sensitive(self._payment() is not None)

    @Gtk.Template.Callback()
    def on_cancel(self, *_args):
        self.close()

    @Gtk.Template.Callback()
    def on_save(self, *_args):
        payment = self._payment()
        if payment:
            self.emit("saved", payment)
            self.close()
