# SPDX-License-Identifier: GPL-3.0-or-later

import sqlite3
from dataclasses import replace
from gettext import gettext as _
from gettext import ngettext

from gi.repository import Adw, Gio, GLib, Gtk, Pango

from . import report
from .core.money import format_money
from .core.splits import balances, main_amount, settle
from .core.store import TripFileError
from .expense_dialog import ExpenseDialog
from .payment_dialog import PaymentDialog
from .trip_dialog import TripDialog
from .widgets import CATEGORY_NAMES, category_icon, format_date, text_row

MAX_FILE_SIZE = 50_000_000


@Gtk.Template(resource_path="/io/github/woidboy/TripPurse/ui/window.ui")
class TripPurseWindow(Adw.ApplicationWindow):
    __gtype_name__ = "TripPurseWindow"

    toasts = Gtk.Template.Child()
    split_view = Gtk.Template.Child()
    trips_stack = Gtk.Template.Child()
    trips_list = Gtk.Template.Child()
    trip_page = Gtk.Template.Child()
    narrow_title = Gtk.Template.Child()
    views = Gtk.Template.Child()
    wide_switcher = Gtk.Template.Child()
    switcher_bar = Gtk.Template.Child()
    trip_menu_button = Gtk.Template.Child()
    expenses_stack = Gtk.Template.Child()
    expenses_page = Gtk.Template.Child()
    balances_page = Gtk.Template.Child()
    settle_page = Gtk.Template.Child()

    def __init__(self, application, store, rates, settings):
        super().__init__(application=application)
        self.store = store
        self.rates = rates
        self.settings = settings
        self.trip = None
        self.trips = []
        # The groups currently shown on each page, so they can be replaced.
        self._groups = {}
        settings.bind("width", self, "default-width", Gio.SettingsBindFlags.DEFAULT)
        settings.bind("height", self, "default-height", Gio.SettingsBindFlags.DEFAULT)
        settings.bind("maximized", self, "maximized", Gio.SettingsBindFlags.DEFAULT)

        for name, callback in (
                ("new-trip", self.on_new_trip), ("edit-trip", self.on_edit_trip),
                ("delete-trip", self.on_delete_trip),
                ("add-expense", self.on_add_expense),
                ("add-payment", self.on_add_payment),
                ("import-trip", self.on_import),
                ("export-trip", self.on_export_trip),
                ("export-csv", self.on_export_csv),
                ("export-pdf", self.on_export_pdf)):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda _a, _p, call=callback: call())
            self.add_action(action)

        last = settings.get_int64("last-trip")
        self.trips = store.trips()
        if self.trips:
            self.trip = next((t for t in self.trips if t.id == last), self.trips[0])
            self.split_view.set_show_content(True)
        self.refresh()

    # Showing data

    def refresh(self):
        """Read everything from the database and show it."""
        self.trips = self.store.trips()
        current = self.trip.id if self.trip else None
        self.trip = next((t for t in self.trips if t.id == current), None)
        self._show_trips()
        self._show_trip()

    def select_trip(self, trip_id):
        self.trip = self.store.trip(trip_id)
        self.settings.set_int64("last-trip", trip_id)
        self.refresh()
        self.split_view.set_show_content(True)

    def _show_trips(self):
        self.trips_list.remove_all()
        for trip in self.trips:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2,
                          margin_top=8, margin_bottom=8)
            box.append(Gtk.Label(label=trip.name, xalign=0,
                                 ellipsize=Pango.EllipsizeMode.END))
            count = len(trip.people)
            box.append(Gtk.Label(
                label=ngettext("{n} person", "{n} people", count).format(n=count),
                xalign=0, css_classes=["dimmed", "caption"]))
            self.trips_list.append(box)
            if self.trip and trip.id == self.trip.id:
                self.trips_list.select_row(
                    self.trips_list.get_row_at_index(self.trips.index(trip)))
        self.trips_stack.set_visible_child_name("list" if self.trips else "empty")

    def _show_trip(self):
        has_trip = self.trip is not None
        for name in ("edit-trip", "delete-trip", "add-expense", "add-payment",
                     "export-trip", "export-csv", "export-pdf"):
            self.lookup_action(name).set_enabled(has_trip)
        for widget in (self.views, self.wide_switcher, self.switcher_bar,
                       self.trip_menu_button):
            widget.set_visible(has_trip)
        if not has_trip:
            self.trip_page.set_title(_("Trip"))
            self.narrow_title.set_title("")
            self.split_view.set_show_content(False)
            return
        trip = self.trip
        self.trip_page.set_title(trip.name)
        self.narrow_title.set_title(trip.name)
        expenses = self.store.expenses(trip.id)
        payments = self.store.payments(trip.id)
        result = balances(trip, expenses, payments)
        total = sum(main_amount(e, trip) for e in expenses)
        self.narrow_title.set_subtitle(
            _("Total {amount}").format(amount=self._money(total)) if expenses else "")
        self.expenses_stack.set_visible_child_name("list" if expenses else "empty")
        self._replace(self.expenses_page, self._expense_groups(expenses, total))
        self._replace(self.balances_page, [self._balance_group(result)])
        self._replace(self.settle_page, self._settle_groups(result, payments))

    def _replace(self, page, groups):
        for group in self._groups.get(page, ()):
            page.remove(group)
        for group in groups:
            page.add(group)
        self._groups[page] = groups

    def _money(self, amount):
        return format_money(amount, self.trip.currency)

    def _expense_groups(self, expenses, total):
        trip, groups, day = self.trip, [], None
        for expense in expenses:
            if expense.date != day:
                day = expense.date
                groups.append(Adw.PreferencesGroup(title=format_date(day)))
                if len(groups) == 1:
                    groups[0].set_header_suffix(Gtk.Label(
                        label=_("Total {amount}").format(amount=self._money(total)),
                        css_classes=["dimmed", "numeric"]))
            payer = trip.person(expense.payer).name
            if len(expense.weights) == len(trip.people):
                subtitle = _("Paid by {name}").format(name=payer)
            elif len(expense.weights) <= 2:
                subtitle = _("Paid by {name} for {people}").format(
                    name=payer, people=", ".join(
                        trip.person(p).name for p in expense.weights))
            else:
                subtitle = _("Paid by {name} for {n} of {all}").format(
                    name=payer, n=len(expense.weights), all=len(trip.people))
            row = text_row(
                expense.title or CATEGORY_NAMES[expense.category], subtitle,
                activatable=True)
            row.add_prefix(Gtk.Image(
                icon_name=category_icon(expense.category),
                tooltip_text=CATEGORY_NAMES[expense.category]))
            amounts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                              valign=Gtk.Align.CENTER)
            amounts.append(Gtk.Label(
                label=self._money(main_amount(expense, trip)), xalign=1,
                css_classes=["numeric"]))
            if expense.currency != trip.currency:
                amounts.append(Gtk.Label(
                    label=format_money(expense.amount, expense.currency),
                    xalign=1, css_classes=["numeric", "caption", "dimmed"]))
            row.add_suffix(amounts)
            row.connect("activated", lambda _r, e=expense: self.edit_expense(e))
            groups[-1].add(row)
        return groups

    def _balance_group(self, result):
        group = Adw.PreferencesGroup()
        for person in self.trip.people:
            balance = result[person.id]
            row = text_row(
                person.name, _("Paid {paid}, share {share}").format(
                    paid=self._money(balance.paid),
                    share=self._money(balance.share)))
            style = "success" if balance.net > 0 else "error"
            labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                             valign=Gtk.Align.CENTER)
            if balance.net:
                labels.append(Gtk.Label(
                    label=self._money(abs(balance.net)), xalign=1,
                    css_classes=["numeric", "heading", style]))
            labels.append(Gtk.Label(
                label=_("Gets back") if balance.net > 0
                else _("Owes") if balance.net < 0 else _("Settled up"),
                xalign=1, css_classes=["caption", "dimmed"]))
            row.add_suffix(labels)
            group.add(row)
        return group

    def _settle_groups(self, result, payments):
        trip = self.trip
        transfers = settle({p: b.net for p, b in result.items()})
        todo = Adw.PreferencesGroup(title=_("To Pay"))
        if not transfers:
            todo.add(Adw.ActionRow(
                title=_("Everyone is settled up"),
                subtitle=_("Nobody owes anything right now")))
        for transfer in transfers:
            sender, receiver, amount = transfer
            row = text_row(self._names(sender, receiver), self._money(amount))
            button = Gtk.Button(label=_("Mark Paid"), valign=Gtk.Align.CENTER)
            button.connect("clicked", lambda _b, t=transfer: self.on_add_payment(t))
            row.add_suffix(button)
            todo.add(row)
        groups = [todo]
        if len(trip.people) > 1:
            other = Adw.PreferencesGroup()
            other.add(Adw.ButtonRow(
                title=_("Record Another Repayment"), action_name="win.add-payment",
                start_icon_name="list-add-symbolic"))
            groups.append(other)
        if payments:
            done = Adw.PreferencesGroup(title=_("Repayments"))
            for payment in payments:
                row = text_row(
                    self._names(payment.sender, payment.receiver),
                    f"{self._money(payment.amount)} · "
                             f"{format_date(payment.date)}")
                button = Gtk.Button(
                    icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER,
                    tooltip_text=_("Delete Repayment"), css_classes=["flat"])
                button.connect(
                    "clicked", lambda _b, p=payment: self.delete_payment(p))
                row.add_suffix(button)
                done.add(row)
            groups.append(done)
        return groups

    def _names(self, sender, receiver):
        return f"{self.trip.person(sender).name} → {self.trip.person(receiver).name}"

    def toast(self, text, undo=None):
        toast = Adw.Toast(use_markup=False)
        toast.set_title(text)
        if undo:
            toast.set_button_label(_("_Undo"))
            toast.connect("button-clicked", lambda _t: undo())
        self.toasts.add_toast(toast)

    # Trips

    @Gtk.Template.Callback()
    def on_trip_activated(self, _list, row):
        self.select_trip(self.trips[row.get_index()].id)

    def on_new_trip(self):
        dialog = TripDialog(currency=self.settings.get_string("currency"))
        dialog.connect("saved", self._on_trip_created)
        dialog.present(self)

    def _on_trip_created(self, _dialog, trip):
        self.store.save_trip(trip)
        self.settings.set_string("currency", trip.currency)
        self.views.set_visible_child_name("expenses")
        self.select_trip(trip.id)

    def on_edit_trip(self):
        dialog = TripDialog(
            self.trip, in_use=self.store.people_in_use(self.trip.id),
            has_expenses=bool(self.store.expenses(self.trip.id)
                              or self.store.payments(self.trip.id)))
        dialog.connect("saved", self._on_trip_edited)
        dialog.present(self)

    def _on_trip_edited(self, _dialog, trip):
        old = self.store.trip(trip.id)
        self.store.save_trip(trip)
        self.refresh()
        # Only ask when something about the ratios was changed just now.
        ratios = {p.id: p.ratio for p in old.people}
        if old.ratio_categories == trip.ratio_categories and all(
                ratios.get(p.id, p.ratio) == p.ratio for p in trip.people):
            return
        outdated = self.store.outdated_expenses(trip)
        if not outdated:
            return
        n = len(outdated)
        alert = Adw.AlertDialog(
            heading=_("Update Earlier Expenses?"),
            body=ngettext(
                "The new ratios apply to new expenses. They would also change "
                "{n} earlier expense.",
                "The new ratios apply to new expenses. They would also change "
                "{n} earlier expenses.", n).format(n=n)
            + " " + _("Expenses you split yourself always stay as they are."))
        alert.add_response("keep", _("_Keep Earlier Ones"))
        alert.add_response("update", _("_Update"))
        alert.set_response_appearance("update", Adw.ResponseAppearance.SUGGESTED)
        alert.set_close_response("keep")

        def answered(_alert, response):
            if response == "update":
                self.store.save_expenses(trip.id, outdated)
                self.refresh()

        alert.connect("response", answered)
        alert.present(self)

    def on_delete_trip(self):
        trip = self.trip
        alert = Adw.AlertDialog(
            heading=_("Delete Trip?"),
            body=_("“{name}” and all its expenses will be permanently deleted.")
            .format(name=trip.name))
        alert.add_response("cancel", _("_Cancel"))
        alert.add_response("delete", _("_Delete"))
        alert.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        alert.set_close_response("cancel")

        def answered(_alert, response):
            if response == "delete":
                self.store.delete_trip(trip.id)
                self.trip = None
                self.refresh()

        alert.connect("response", answered)
        alert.present(self)

    # Expenses

    def _recent_currencies(self):
        """Currencies of this trip, the one entered last first."""
        expenses = sorted(self.store.expenses(self.trip.id),
                          key=lambda e: e.id, reverse=True)
        return list(dict.fromkeys(e.currency for e in expenses))

    def on_add_expense(self):
        self._open_expense(None)

    def edit_expense(self, expense):
        self._open_expense(expense)

    def _open_expense(self, expense):
        dialog = ExpenseDialog(
            self.trip, self.rates, expense, self._recent_currencies())
        dialog.connect("saved", self._on_expense_saved)
        dialog.connect("deleted", self._on_expense_deleted)
        dialog.present(self)

    def _on_expense_saved(self, _dialog, expense):
        self.store.save_expense(self.trip.id, expense)
        self.refresh()

    def _on_expense_deleted(self, _dialog, expense):
        trip_id = self.trip.id
        self.store.delete_expense(expense.id)
        self.refresh()
        self.toast(_("Expense deleted"), lambda: self._restore(
            trip_id, lambda: self.store.save_expense(
                trip_id, replace(expense, id=None))))

    def _restore(self, trip_id, save):
        """Undo a deletion, unless its trip or people are gone by now."""
        if self.store.trip(trip_id):
            try:
                save()
            except sqlite3.Error:
                self.toast(_("Could not undo"))
        self.refresh()

    # Repayments

    def on_add_payment(self, suggestion=None):
        dialog = PaymentDialog(self.trip, suggestion)
        dialog.connect("saved", self._on_payment_saved)
        dialog.present(self)

    def _on_payment_saved(self, _dialog, payment):
        self.store.add_payment(self.trip.id, payment)
        self.refresh()

    def delete_payment(self, payment):
        trip_id = self.trip.id
        self.store.delete_payment(payment.id)
        self.refresh()
        self.toast(_("Repayment deleted"), lambda: self._restore(
            trip_id, lambda: self.store.add_payment(
                trip_id, replace(payment, id=None))))

    # Files

    def _save_file(self, extension, data):
        name = "".join(c for c in self.trip.name if c not in '/\\:*?"<>|').strip(" .")
        dialog = Gtk.FileDialog(
            initial_name=f"{name or 'trip'}.{extension}")

        def written(file, result):
            try:
                file.replace_contents_finish(result)
                self.toast(_("File saved"))
            except GLib.Error as error:
                self.toast(_("Could not save: {error}").format(error=error.message))

        def chosen(dialog_, result):
            try:
                file = dialog_.save_finish(result)
            except GLib.Error:
                return  # cancelled
            file.replace_contents_bytes_async(
                GLib.Bytes.new(data), None, False,
                Gio.FileCreateFlags.REPLACE_DESTINATION, None, written)

        dialog.save(self, None, chosen)

    def on_export_trip(self):
        self._save_file("trip", self.store.export_trip(self.trip.id).encode())

    def on_export_csv(self):
        self._save_file("csv", report.to_csv(
            self.trip, self.store.expenses(self.trip.id)).encode())

    def on_export_pdf(self):
        self._save_file("pdf", report.to_pdf(
            self.trip, self.store.expenses(self.trip.id),
            self.store.payments(self.trip.id)))

    def on_import(self):
        trip_files = Gtk.FileFilter(name=_("Trip Files"))
        trip_files.add_suffix("trip")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(trip_files)
        dialog = Gtk.FileDialog(title=_("Import Trip"), filters=filters)

        def chosen(dialog_, result):
            try:
                file = dialog_.open_finish(result)
            except GLib.Error:
                return  # cancelled
            self.import_file(file)

        dialog.open(self, None, chosen)

    def import_file(self, file):
        def loaded(file_, result):
            try:
                _ok, contents, _etag = file_.load_contents_finish(result)
                if len(contents) > MAX_FILE_SIZE:
                    raise TripFileError("too large")
                trip_id = self.store.import_trip(bytes(contents).decode("utf-8"))
            except GLib.Error as error:
                self.toast(_("Could not open: {error}").format(error=error.message))
            except (TripFileError, UnicodeDecodeError) as error:
                print(f"Could not import: {error}")
                self.toast(_("This is not a valid trip file"))
            else:
                self.select_trip(trip_id)
                self.toast(_("Trip imported as a new trip"))

        file.load_contents_async(None, loaded)
