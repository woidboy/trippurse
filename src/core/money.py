# SPDX-License-Identifier: GPL-3.0-or-later

"""Amounts are whole minor units (cents). Floats are never used."""

import locale
import re
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from .currencies import SYMBOLS, decimals

MAX_MINOR = 10**14


class ParseError(ValueError):
    pass


def _separators():
    conv = locale.localeconv()
    return conv["decimal_point"] or ".", conv["thousands_sep"] or ""


def to_plain(minor, code):
    """'1234.50', without grouping; used in entries and CSV files."""
    digits = decimals(code)
    return f"{Decimal(minor).scaleb(-digits):.{digits}f}"


def to_entry(minor, code):
    return to_plain(minor, code).replace(".", _separators()[0])


def format_money(minor, code):
    point, group = _separators()
    whole, _, frac = to_plain(abs(minor), code).partition(".")
    if group:
        whole = f"{int(whole):,}".replace(",", group)
    number = whole + (point + frac if frac else "")
    sign = "−" if minor < 0 else ""
    symbol = SYMBOLS.get(code)
    return f"{sign}{symbol}{number}" if symbol else f"{sign}{number} {code}"


def format_decimal(value):
    text = f"{Decimal(value):f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", _separators()[0])


def parse_money(text, code):
    """Accept 12.50, 12,50, 1 234,50, 1,234.50 and 1.234,50."""
    digits = decimals(code)
    text = re.sub(r"[\s'’  ]", "", text)
    if not re.fullmatch(r"[0-9][0-9.,]*|[.,][0-9]+", text) or len(text) > 24:
        raise ParseError(text)
    last = max(text.rfind("."), text.rfind(","))
    whole, frac = text, ""
    if last >= 0:
        separator, other = text[last], "," if text[last] == "." else "."
        tail = text[last + 1:]
        mixed = other in text
        repeated = text.count(separator) > 1
        looks_grouped = re.fullmatch(
            r"[1-9][0-9]{0,2}(?:\%s[0-9]{3})+" % separator, text)
        if repeated:
            if mixed or not looks_grouped:
                raise ParseError(text)
            whole = text.replace(separator, "")
        elif len(tail) <= digits or not tail:
            whole, frac = text[:last], tail
            if mixed and not re.fullmatch(
                    r"[0-9]{1,3}(?:\%s[0-9]{3})+" % other, whole):
                raise ParseError(text)
            whole = whole.replace(other, "")
        elif looks_grouped and not mixed:
            whole = text.replace(separator, "")
        else:
            raise ParseError(text)
    minor = int((whole or "0") + frac.ljust(digits, "0"))
    if minor > MAX_MINOR:
        raise ParseError(text)
    return minor


def parse_decimal(text):
    """A plain non-negative number such as a ratio, percentage or rate."""
    text = text.strip().replace(",", ".")
    if not re.fullmatch(r"[0-9]{1,12}(\.[0-9]{0,18})?|\.[0-9]{1,18}", text):
        raise ParseError(text)
    return Decimal(text)


def convert(minor, source, target, rate):
    """Convert, where `rate` is how much `target` one `source` is worth."""
    exact = Fraction(minor) * Fraction(rate)
    shift = decimals(target) - decimals(source)
    exact *= Fraction(10) ** shift
    return int((exact + Fraction(1, 2)).__floor__())


def rate_from_amounts(minor, source, converted, target):
    """The rate at which `minor` becomes exactly `converted`."""
    shift = decimals(source) - decimals(target)
    exact = Fraction(converted, minor) * Fraction(10) ** shift
    # 18 significant digits keeps convert() exact for any allowed amount.
    value = Decimal(exact.numerator) / Decimal(exact.denominator)
    places = max(0, 17 - value.adjusted())
    return value.quantize(Decimal(1).scaleb(-min(places, 18)), ROUND_HALF_UP)
