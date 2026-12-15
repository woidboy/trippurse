# SPDX-License-Identifier: GPL-3.0-or-later

import locale
import os
from gettext import gettext as _

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from .core.rates import Rates  # noqa: E402
from .core.store import Store  # noqa: E402
from .window import TripPurseWindow  # noqa: E402

APP_ID = "io.github.woidboy.TripPurse"


class Application(Adw.Application):
    def __init__(self, version):
        super().__init__(
            application_id=APP_ID,
            resource_base_path="/io/github/woidboy/TripPurse")
        self.version = version
        self.store = None
        for name, callback, keys in (
                ("quit", lambda *_a: self.quit(), ["<Control>q"]),
                ("about", self.on_about, [])):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
            self.set_accels_for_action(f"app.{name}", keys)
        self.set_accels_for_action("win.new-trip", ["<Control><Shift>n"])
        self.set_accels_for_action("win.add-expense", ["<Control>n"])
        self.set_accels_for_action("win.edit-trip", ["<Control>e"])

    def do_startup(self):
        Adw.Application.do_startup(self)
        data = os.path.join(GLib.get_user_data_dir(), "trip-purse")
        cache = os.path.join(GLib.get_user_cache_dir(), "trip-purse")
        os.makedirs(data, mode=0o700, exist_ok=True)
        os.makedirs(cache, mode=0o700, exist_ok=True)
        self.store = Store(os.path.join(data, "trips.db"))
        self.rates = Rates(os.path.join(cache, "rates.json"))
        self.settings = Gio.Settings.new(APP_ID)

    def do_activate(self):
        window = self.props.active_window or TripPurseWindow(
            self, self.store, self.rates, self.settings)
        window.present()

    def on_about(self, *_args):
        Adw.AboutDialog(
            application_name=_("Trip Purse"), application_icon=APP_ID,
            version=self.version, developer_name="woidboy",
            developers=["woidboy https://github.com/woidboy"],
            copyright="© 2026 woidboy",
            website="https://github.com/woidboy/trippurse",
            issue_url="https://github.com/woidboy/trippurse/issues",
            license_type=Gtk.License.GPL_3_0,
            comments=_("Share expenses on a trip and settle up fairly"),
            # Translators: your name, one per line
            translator_credits=_("translator-credits"),
        ).present(self.props.active_window)


def main(version, argv):
    try:
        locale.setlocale(locale.LC_ALL, "")
    except locale.Error:
        pass
    return Application(version).run(argv)
