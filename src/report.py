# SPDX-License-Identifier: GPL-3.0-or-later

"""CSV and PDF versions of a trip."""

import csv
import io
from gettext import gettext as _

import cairo
import gi

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo  # noqa: E402

from .core.money import format_money, to_plain  # noqa: E402
from .core.splits import (balances, main_amount, settle,  # noqa: E402
                          shares_in_trip_currency)
from .widgets import CATEGORY_NAMES, format_date  # noqa: E402


def _cell(text):
    """Keep spreadsheets from running text as a formula."""
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def to_csv(trip, expenses):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([
        _("Date"), _("What For"), _("Category"), _("Paid By"), _("Amount"),
        _("Currency"), _("Exchange Rate"),
        _("Amount in {currency}").format(currency=trip.currency),
        *(_cell(p.name) for p in trip.people), _("Note")])
    for e in sorted(expenses, key=lambda e: (e.date, e.id)):
        parts = shares_in_trip_currency(e, trip)
        writer.writerow([
            e.date, _cell(e.title), CATEGORY_NAMES[e.category],
            _cell(trip.person(e.payer).name), to_plain(e.amount, e.currency),
            e.currency, f"{e.rate:f}",
            to_plain(main_amount(e, trip), trip.currency),
            *(to_plain(parts.get(p.id, 0), trip.currency) for p in trip.people),
            _cell(e.note)])
    # The mark at the start makes Excel read the file as UTF-8.
    return "﻿" + out.getvalue()


WIDTH, HEIGHT, MARGIN = 595, 842, 50  # A4 in points


class _Page:
    def __init__(self, stream):
        self.surface = cairo.PDFSurface(stream, WIDTH, HEIGHT)
        self.cr = cairo.Context(self.surface)
        self.y = MARGIN

    def _layout(self, text, width, size, bold):
        layout = PangoCairo.create_layout(self.cr)
        font = Pango.FontDescription("Adwaita Sans, Sans")
        font.set_absolute_size(size * Pango.SCALE)
        if bold:
            font.set_weight(Pango.Weight.BOLD)
        layout.set_font_description(font)
        layout.set_width(int(width * Pango.SCALE))
        layout.set_wrap(Pango.WrapMode.WORD_CHAR)
        layout.set_text(text, -1)
        return layout

    def row(self, left, right="", detail="", size=10.5, bold=False, gap=5):
        full = WIDTH - 2 * MARGIN
        right_layout = self._layout(right, full * 0.35, size, bold)
        right_layout.set_alignment(Pango.Alignment.RIGHT)
        left_width = full * (0.62 if right else 1)
        left_layout = self._layout(left, left_width, size, bold)
        detail_layout = self._layout(detail, left_width, 8.5, False)
        left_height = left_layout.get_pixel_size()[1]
        height = max(left_height + (detail_layout.get_pixel_size()[1]
                                    if detail else 0),
                     right_layout.get_pixel_size()[1])
        if self.y + height > HEIGHT - MARGIN and self.y > MARGIN:
            self.surface.show_page()
            self.y = MARGIN
        self._draw(left_layout, MARGIN, self.y, 0.1)
        if right:
            self._draw(right_layout, WIDTH - MARGIN - full * 0.35, self.y, 0.1)
        if detail:
            self._draw(detail_layout, MARGIN, self.y + left_height, 0.4)
        self.y += height + gap

    def _draw(self, layout, x, y, grey):
        self.cr.set_source_rgb(grey, grey, grey)
        self.cr.move_to(x, y)
        PangoCairo.show_layout(self.cr, layout)

    def heading(self, text):
        # Do not leave a heading alone at the bottom of a page.
        if self.y > HEIGHT - MARGIN - 70:
            self.surface.show_page()
            self.y = MARGIN
        self.y += 14
        self.row(text, size=14, bold=True, gap=7)


def to_pdf(trip, expenses, payments):
    def money(amount):
        return format_money(amount, trip.currency)

    def name(person_id):
        return trip.person(person_id).name

    stream = io.BytesIO()
    page = _Page(stream)
    page.row(trip.name, size=22, bold=True)
    page.row(_("Total spent: {amount}").format(
        amount=money(sum(main_amount(e, trip) for e in expenses))), size=12)
    result = balances(trip, expenses, payments)
    page.heading(_("Balances"))
    for person in trip.people:
        balance = result[person.id]
        page.row(person.name, balance_text(balance.net, trip.currency),
                 _("Paid {paid}, share {share}").format(
                     paid=money(balance.paid), share=money(balance.share)))
    page.heading(_("Settle Up"))
    transfers = settle({p: b.net for p, b in result.items()})
    for sender, receiver, amount in transfers:
        page.row(f"{name(sender)} → {name(receiver)}", money(amount))
    if not transfers:
        page.row(_("Everyone is settled up"))
    if payments:
        page.heading(_("Repayments"))
        for p in payments:
            page.row(f"{name(p.sender)} → {name(p.receiver)}", money(p.amount),
                     format_date(p.date))
    if expenses:
        page.heading(_("Expenses"))
    for e in sorted(expenses, key=lambda e: (e.date, e.id)):
        parts = shares_in_trip_currency(e, trip)
        detail = [_("{date}, paid by {name}").format(
            date=format_date(e.date), name=name(e.payer))]
        if e.currency != trip.currency:
            detail.append(format_money(e.amount, e.currency))
        split = ", ".join(f"{name(p)} {money(part)}" for p, part in parts.items())
        lines = " · ".join(detail) + "\n" + split
        if e.note:
            lines += "\n" + e.note
        page.row(e.title or CATEGORY_NAMES[e.category],
                 money(main_amount(e, trip)), lines, gap=8)
    page.surface.finish()
    return stream.getvalue()


def balance_text(net, currency):
    if net > 0:
        return _("gets back {amount}").format(amount=format_money(net, currency))
    if net < 0:
        return _("owes {amount}").format(amount=format_money(-net, currency))
    return _("settled up")
