# SPDX-License-Identifier: GPL-3.0-or-later

"""Daily reference rates from the European Central Bank."""

import json
import os
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from decimal import Context, Decimal

URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist-90d.xml"
MAX_BYTES = 5_000_000


def parse(xml):
    """Return {day: {currency: units per euro}} as strings."""
    days = {}
    for cube in ET.fromstring(xml).iter():
        day = cube.get("time")
        if day:
            days[date.fromisoformat(day).isoformat()] = {
                c.get("currency"): c.get("rate") for c in cube
                if Decimal(c.get("rate")) > 0}
    if not days:
        raise ValueError("no rates in the answer")
    return days


def download():
    with urllib.request.urlopen(URL, timeout=15) as response:
        return parse(response.read(MAX_BYTES))


class Rates:
    def __init__(self, cache_path, fetch=download):
        self.cache_path = cache_path
        self.fetch = fetch
        self.fetched, self.days = "", {}
        try:
            with open(cache_path, encoding="utf-8") as file:
                data = json.load(file)
            self.fetched, self.days = data["fetched"], data["days"]
        except (OSError, ValueError, KeyError, TypeError):
            pass

    @property
    def fresh(self):
        return bool(self.days) and self.fetched == date.today().isoformat()

    def update(self):
        """Download the rates. Blocks, so call it from a thread."""
        days = self.fetch()
        fetched = date.today().isoformat()
        temporary = self.cache_path + ".new"
        with open(temporary, "w", encoding="utf-8") as file:
            json.dump({"fetched": fetched, "days": days}, file)
        os.replace(temporary, self.cache_path)
        self.fetched, self.days = fetched, days

    def lookup(self, source, target, day):
        """Return (rate, day of the rate), or None if it is not covered.

        Uses the last rate published on or before `day`; for dates before
        the 90 days on file, the oldest one.
        """
        if not self.days:
            return None
        earlier = [d for d in self.days if d <= day]
        found = max(earlier) if earlier else min(self.days)
        table = {"EUR": "1", **self.days[found]}
        if source not in table or target not in table:
            return None
        rate = Context(prec=6).divide(Decimal(table[target]), Decimal(table[source]))
        return rate, found
