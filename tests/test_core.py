# SPDX-License-Identifier: GPL-3.0-or-later

import random
import sys
from decimal import Decimal as D
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from core import rates  # noqa: E402
from core.money import (ParseError, convert, format_money, parse_money,  # noqa: E402
                        rate_from_amounts)
from core.splits import (EQUAL, EXACT, PERCENT, SHARES, Expense, Payment,  # noqa: E402
                         Person, Trip, allocate, balances, check_split,
                         default_split, settle, shares_in_expense_currency)
from core.store import TripFileError, Store  # noqa: E402


@pytest.mark.parametrize("text,code,minor", [
    ("12.50", "EUR", 1250), ("12,5", "EUR", 1250), ("1,234.50", "EUR", 123450),
    ("1.234,50", "EUR", 123450), ("1 234,50", "NOK", 123450),
    ("1,000", "EUR", 100000), ("1.234.567", "EUR", 123456700),
    ("1,000", "JPY", 1000), ("1.250", "KWD", 1250), (".5", "EUR", 50),
    ("7.", "EUR", 700)])
def test_parse(text, code, minor):
    assert parse_money(text, code) == minor


@pytest.mark.parametrize("text,code", [
    ("", "EUR"), ("abc", "EUR"), ("-5", "EUR"), ("1.2345", "EUR"), ("1.5", "JPY"),
    ("0,123", "EUR"), ("1.2.3", "EUR"), ("12,34.5", "EUR"), (".", "EUR"), ("1e5", "EUR")])
def test_parse_rejects(text, code):
    with pytest.raises(ParseError):
        parse_money(text, code)


def test_format_and_convert():
    assert format_money(-1250, "EUR") == "−€12.50"
    assert format_money(1250, "JPY") == "¥1250"
    assert convert(1000, "JPY", "EUR", D("0.0061")) == 610
    assert convert(1234, "EUR", "JPY", D("163.5")) == 2018


def test_rate_from_amounts_is_exact():
    rng = random.Random(1)
    for _ in range(3000):
        source, target = rng.choice(["JPY", "EUR", "KWD", "VND"]), rng.choice(["EUR", "JPY", "KWD"])
        amount, converted = rng.randint(1, 10**9), rng.randint(1, 10**7)
        rate = rate_from_amounts(amount, source, converted, target)
        assert convert(amount, source, target, rate) == converted


def test_ratio_example():
    """Four people share 70 euro and Ben counts half."""
    trip = Trip("t", "EUR", [Person("Anna", id=1), Person("Ben", D("0.5"), 2),
                             Person("C", id=3), Person("D", id=4)])
    mode, weights = default_split(trip, "food", [1, 2, 3, 4])
    e = Expense(1, 7000, "EUR", D(1), "2026-01-01", mode=mode, weights=weights)
    assert shares_in_expense_currency(e) == {1: 2000, 2: 1000, 3: 2000, 4: 2000}
    trip.ratio_categories = ("food", "drinks")
    assert default_split(trip, "lodging", [1, 2])[0] == EQUAL
    assert default_split(trip, "food", [1, 3])[0] == EQUAL
    assert default_split(trip, "food", [1, 2])[0] == SHARES


def test_allocate_always_adds_up():
    rng = random.Random(2)
    for _ in range(3000):
        weights = {i: D(rng.randint(0, 300)) / 100 for i in range(rng.randint(1, 9))}
        weights[0] += 1
        total = rng.randint(0, 100000)
        parts = allocate(total, weights, rng.randint(0, 99))
        assert sum(parts.values()) == total
        for i, part in parts.items():
            assert abs(part - D(total) * weights[i] / sum(weights.values())) < 1


def test_check_split():
    def e(mode, weights):
        return check_split(Expense(1, 1000, "EUR", D(1), "2026-01-01", mode=mode, weights=weights))
    assert e(PERCENT, {1: D("33.3"), 2: D("66.7")}) is None
    assert e(PERCENT, {1: D(90)}) == ("percent", D(10))
    assert e(EXACT, {1: D(400), 2: D(700)}) == ("exact", -100)
    assert e(EQUAL, {}) == ("nobody", 0)
    assert e(SHARES, {1: D(0)}) == ("zero", 0)


def test_settle():
    assert settle({1: 2000, 2: -1000, 3: -1000}) == [(2, 1, 1000), (3, 1, 1000)]
    # Two separate pairs: greedy alone would need three payments.
    assert len(settle({1: 50, 2: 40, 3: -30, 4: -20, 5: -40})) == 3
    assert settle({1: 0}) == []
    rng = random.Random(3)
    for _ in range(60):
        nets = {i: rng.randint(-50, 50) for i in range(rng.randint(1, 10))}
        nets[99] = -sum(nets.values())
        people = sum(1 for n in nets.values() if n)
        result = settle(nets)
        for sender, receiver, amount in result:
            assert amount > 0
            nets[sender] += amount
            nets[receiver] -= amount
        assert not any(nets.values()) and len(result) <= max(0, people - 1)


def sample(path=":memory:"):
    store = Store(path)
    trip = store.save_trip(Trip("Lofoten", "EUR", [
        Person("Anna"), Person("Ben", D("0.5")), Person("Carla")], ("food",)))
    a, b, c = (p.id for p in trip.people)
    for category, amount, currency, rate, people in (
            ("food", 5000, "EUR", "1", [a, b, c]),
            ("lodging", 120001, "NOK", "0.0853", [a, b, c]),
            ("activities", 10000, "EUR", "1", [b, c])):
        mode, weights = default_split(trip, category, people)
        store.save_expense(trip.id, Expense(a, amount, currency, D(rate), "2026-07-01",
                                            category, category, "", mode, weights))
    store.add_payment(trip.id, Payment(b, a, 1000, "2026-07-02"))
    return store, trip


def test_balances_and_round_trip():
    store, trip = sample()
    result = balances(trip, store.expenses(trip.id), store.payments(trip.id))
    assert sum(b.net for b in result.values()) == 0
    new = store.import_trip(store.export_trip(trip.id))
    assert store.export_trip(new) == store.export_trip(trip.id)
    copy = balances(store.trip(new), store.expenses(new), store.payments(new))
    assert [b.net for b in copy.values()] == [b.net for b in result.values()]
    store.delete_trip(trip.id)
    assert store.expenses(trip.id) == [] and len(store.expenses(new)) == 3


def test_ratio_change_only_touches_untouched_expenses():
    store, trip = sample()
    food = [e for e in store.expenses(trip.id) if e.category == "food"][0]
    trip.people[1].ratio = D("0.75")
    store.save_trip(trip)
    assert [e.id for e in store.outdated_expenses(trip)] == [food.id]
    food.automatic = False
    store.save_expense(trip.id, food)
    assert store.outdated_expenses(trip) == []


def test_bad_files_leave_nothing_behind():
    store, trip = sample()
    good = store.export_trip(trip.id)
    for bad in ("", "[]", "{}", good.replace('"payer": 0', '"payer": 9'),
                good.replace('"amount": 5000', '"amount": -5'),
                good.replace("2026-07-01", "yesterday"),
                good.replace('"rate": "0.0853"', '"rate": "NaN"'),
                good.replace('"version": 1', '"version": 2')):
        with pytest.raises(TripFileError):
            store.import_trip(bad)
    assert len(store.trips()) == 1


def test_people_in_use():
    store, trip = sample()
    trip.people.append(Person("Dan"))
    store.save_trip(trip)
    assert trip.people[-1].id not in store.people_in_use(trip.id)
    trip.people.pop()
    store.save_trip(trip)
    assert len(store.trip(trip.id).people) == 3


XML = b"""<?xml version="1.0"?><gesmes:Envelope xmlns:gesmes="http://www.gesmes.org/xml/2002-08-01"
 xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref"><Cube>
<Cube time="2026-07-03"><Cube currency="NOK" rate="11.5"/><Cube currency="USD" rate="1.15"/></Cube>
<Cube time="2026-07-02"><Cube currency="NOK" rate="11.0"/><Cube currency="USD" rate="1.10"/></Cube>
</Cube></gesmes:Envelope>"""


def test_rates(tmp_path):
    path = str(tmp_path / "rates.json")
    r = rates.Rates(path, lambda: rates.parse(XML))
    assert r.lookup("NOK", "EUR", "2026-07-03") is None
    r.update()
    r = rates.Rates(path)
    assert r.fresh
    assert r.lookup("EUR", "NOK", "2026-07-05") == (D("11.5"), "2026-07-03")
    assert r.lookup("USD", "NOK", "2026-07-02") == (D(10), "2026-07-02")
    assert r.lookup("THB", "EUR", "2026-07-02") is None
