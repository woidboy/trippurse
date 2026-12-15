# SPDX-License-Identifier: GPL-3.0-or-later

"""SQLite storage, plus trip files for sharing."""

import json
import sqlite3
from datetime import date
from decimal import Decimal

from .currencies import CURRENCIES
from .money import MAX_MINOR, convert, parse_decimal
from .splits import (CATEGORIES, MODES, Expense, Payment, Person, Trip,
                     check_split, default_split)

SCHEMA = """
CREATE TABLE trips (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, currency TEXT NOT NULL,
  ratio_categories TEXT);
CREATE TABLE people (
  id INTEGER PRIMARY KEY,
  trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  name TEXT NOT NULL, ratio TEXT NOT NULL, position INTEGER NOT NULL);
CREATE TABLE expenses (
  id INTEGER PRIMARY KEY,
  trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  payer INTEGER NOT NULL REFERENCES people(id) DEFERRABLE INITIALLY DEFERRED,
  amount INTEGER NOT NULL, currency TEXT NOT NULL, rate TEXT NOT NULL,
  date TEXT NOT NULL, title TEXT NOT NULL, category TEXT NOT NULL,
  note TEXT NOT NULL, mode TEXT NOT NULL, automatic INTEGER NOT NULL);
CREATE TABLE splits (
  expense_id INTEGER NOT NULL REFERENCES expenses(id) ON DELETE CASCADE,
  person_id INTEGER NOT NULL REFERENCES people(id) DEFERRABLE INITIALLY DEFERRED,
  weight TEXT NOT NULL, PRIMARY KEY (expense_id, person_id));
CREATE TABLE payments (
  id INTEGER PRIMARY KEY,
  trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
  sender INTEGER NOT NULL REFERENCES people(id) DEFERRABLE INITIALLY DEFERRED,
  receiver INTEGER NOT NULL REFERENCES people(id) DEFERRABLE INITIALLY DEFERRED,
  amount INTEGER NOT NULL, date TEXT NOT NULL);
CREATE INDEX people_trip ON people(trip_id);
CREATE INDEX expenses_trip ON expenses(trip_id);
CREATE INDEX payments_trip ON payments(trip_id);
PRAGMA user_version = 1;
"""

FILE_FORMAT = "trip-purse"
FILE_VERSION = 1


class TripFileError(ValueError):
    """The file is not a usable trip file."""


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA foreign_keys = ON")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            self.db.executescript("BEGIN;" + SCHEMA + "COMMIT;")
        elif version > 1:
            raise RuntimeError("The database was made by a newer version")

    # Trips

    def trips(self):
        rows = self.db.execute("SELECT id FROM trips ORDER BY id DESC")
        return [self.trip(row[0]) for row in rows.fetchall()]

    def trip(self, trip_id):
        row = self.db.execute(
            "SELECT name, currency, ratio_categories FROM trips WHERE id = ?",
            (trip_id,)).fetchone()
        if row is None:
            return None
        people = [Person(name, Decimal(ratio), id_) for id_, name, ratio in
                  self.db.execute("SELECT id, name, ratio FROM people"
                                  " WHERE trip_id = ? ORDER BY position, id",
                                  (trip_id,))]
        categories = None if row[2] is None else tuple(json.loads(row[2]))
        return Trip(row[0], row[1], people, categories, trip_id)

    def save_trip(self, trip):
        """Insert or update a trip. People missing from the list are removed."""
        categories = (None if trip.ratio_categories is None
                      else json.dumps(list(trip.ratio_categories)))
        values = (trip.name, trip.currency, categories)
        with self.db:
            if trip.id is None:
                trip.id = self.db.execute(
                    "INSERT INTO trips (name, currency, ratio_categories)"
                    " VALUES (?, ?, ?)", values).lastrowid
            else:
                self.db.execute(
                    "UPDATE trips SET name = ?, currency = ?,"
                    " ratio_categories = ? WHERE id = ?", (*values, trip.id))
                keep = {p.id for p in trip.people}
                for (id_,) in self.db.execute(
                        "SELECT id FROM people WHERE trip_id = ?",
                        (trip.id,)).fetchall():
                    if id_ not in keep:
                        self.db.execute("DELETE FROM people WHERE id = ?", (id_,))
            for position, person in enumerate(trip.people):
                row = (person.name, f"{person.ratio:f}", position)
                if person.id is None:
                    person.id = self.db.execute(
                        "INSERT INTO people (name, ratio, position, trip_id)"
                        " VALUES (?, ?, ?, ?)", (*row, trip.id)).lastrowid
                else:
                    self.db.execute(
                        "UPDATE people SET name = ?, ratio = ?, position = ?"
                        " WHERE id = ?", (*row, person.id))
        return trip

    def delete_trip(self, trip_id):
        with self.db:
            self.db.execute("DELETE FROM trips WHERE id = ?", (trip_id,))

    def people_in_use(self, trip_id):
        """Ids of people who appear in an expense or repayment."""
        return {row[0] for row in self.db.execute(
            "SELECT payer FROM expenses WHERE trip_id = :t"
            " UNION SELECT person_id FROM splits JOIN expenses"
            "  ON expenses.id = expense_id WHERE trip_id = :t"
            " UNION SELECT sender FROM payments WHERE trip_id = :t"
            " UNION SELECT receiver FROM payments WHERE trip_id = :t",
            {"t": trip_id})}

    # Expenses

    def expenses(self, trip_id):
        weights = {}
        for expense_id, person_id, weight in self.db.execute(
                "SELECT expense_id, person_id, weight FROM splits"
                " JOIN expenses ON expenses.id = expense_id"
                " JOIN people ON people.id = person_id"
                " WHERE expenses.trip_id = ? ORDER BY position, people.id",
                (trip_id,)):
            weights.setdefault(expense_id, {})[person_id] = Decimal(weight)
        return [Expense(payer, amount, currency, Decimal(rate), day, title,
                        category, note, mode, weights.get(id_, {}),
                        bool(automatic), id_)
                for (id_, payer, amount, currency, rate, day, title, category,
                     note, mode, automatic) in self.db.execute(
                    "SELECT id, payer, amount, currency, rate, date, title,"
                    " category, note, mode, automatic FROM expenses"
                    " WHERE trip_id = ? ORDER BY date DESC, id DESC", (trip_id,))]

    def save_expense(self, trip_id, expense):
        with self.db:
            self._write_expense(trip_id, expense)
        return expense

    def _write_expense(self, trip_id, e):
        if check_split(e) is not None:
            raise ValueError("the split does not add up")
        values = (trip_id, e.payer, e.amount, e.currency, f"{e.rate:f}", e.date,
                  e.title, e.category, e.note, e.mode, int(e.automatic))
        if e.id is None:
            e.id = self.db.execute(
                "INSERT INTO expenses (trip_id, payer, amount, currency, rate,"
                " date, title, category, note, mode, automatic)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", values).lastrowid
        else:
            self.db.execute(
                "UPDATE expenses SET trip_id = ?, payer = ?, amount = ?,"
                " currency = ?, rate = ?, date = ?, title = ?, category = ?,"
                " note = ?, mode = ?, automatic = ? WHERE id = ?",
                (*values, e.id))
            self.db.execute("DELETE FROM splits WHERE expense_id = ?", (e.id,))
        self.db.executemany("INSERT INTO splits VALUES (?, ?, ?)",
                            [(e.id, p, f"{w:f}") for p, w in e.weights.items()])

    def delete_expense(self, expense_id):
        with self.db:
            self.db.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))

    def outdated_expenses(self, trip):
        """Untouched expenses that the trip's current ratios would change."""
        result = []
        for expense in self.expenses(trip.id):
            if not expense.automatic:
                continue
            mode, weights = default_split(trip, expense.category, expense.weights)
            if (mode, weights) != (expense.mode, expense.weights):
                expense.mode, expense.weights = mode, weights
                result.append(expense)
        return result

    def save_expenses(self, trip_id, expenses):
        with self.db:
            for expense in expenses:
                self._write_expense(trip_id, expense)

    # Repayments

    def payments(self, trip_id):
        return [Payment(*row[1:], id=row[0]) for row in self.db.execute(
            "SELECT id, sender, receiver, amount, date FROM payments"
            " WHERE trip_id = ? ORDER BY date DESC, id DESC", (trip_id,))]

    def add_payment(self, trip_id, payment):
        with self.db:
            payment.id = self.db.execute(
                "INSERT INTO payments (trip_id, sender, receiver, amount, date)"
                " VALUES (?, ?, ?, ?, ?)",
                (trip_id, payment.sender, payment.receiver, payment.amount,
                 payment.date)).lastrowid
        return payment

    def delete_payment(self, payment_id):
        with self.db:
            self.db.execute("DELETE FROM payments WHERE id = ?", (payment_id,))

    # Trip files

    def export_trip(self, trip_id):
        trip = self.trip(trip_id)
        index = {p.id: i for i, p in enumerate(trip.people)}
        return json.dumps({
            "format": FILE_FORMAT, "version": FILE_VERSION,
            "name": trip.name, "currency": trip.currency,
            "ratio_categories": trip.ratio_categories,
            "people": [{"name": p.name, "ratio": f"{p.ratio:f}"}
                       for p in trip.people],
            "expenses": [{
                "payer": index[e.payer], "amount": e.amount,
                "currency": e.currency, "rate": f"{e.rate:f}", "date": e.date,
                "title": e.title, "category": e.category, "note": e.note,
                "mode": e.mode, "automatic": e.automatic,
                "split": [[index[p], f"{w:f}"] for p, w in e.weights.items()],
            } for e in reversed(self.expenses(trip_id))],
            "payments": [{
                "from": index[p.sender], "to": index[p.receiver],
                "amount": p.amount, "date": p.date,
            } for p in reversed(self.payments(trip_id))],
        }, ensure_ascii=False, indent=2)

    def import_trip(self, text):
        """Add the trip in a trip file as a new trip and return its id."""
        try:
            return self._import(json.loads(text))
        except (ValueError, KeyError, TypeError, IndexError, AttributeError,
                ArithmeticError, RecursionError, sqlite3.Error) as error:
            raise TripFileError(str(error)) from error

    def _import(self, data):
        def check(condition, message):
            if not condition:
                raise ValueError(message)

        def text(value, limit=2000):
            check(isinstance(value, str) and len(value) <= limit, "bad text")
            return value

        def amount(value):
            check(type(value) is int and 0 < value <= MAX_MINOR, "bad amount")
            return value

        def day(value):
            return date.fromisoformat(text(value, 10)).isoformat()

        def currency(value):
            check(value in CURRENCIES, "unknown currency")
            return value

        check(data["format"] == FILE_FORMAT, "not a trip file")
        check(data["version"] == FILE_VERSION, "made by a newer version")
        categories = data["ratio_categories"]
        if categories is not None:
            check(all(c in CATEGORIES for c in categories), "bad category")
            categories = tuple(categories)
        trip = Trip(text(data["name"], 200), currency(data["currency"]), [
            Person(text(p["name"], 200), parse_decimal(p["ratio"]))
            for p in data["people"]], categories)
        check(trip.name.strip() and trip.people, "empty trip")
        check(all(p.name.strip() for p in trip.people), "empty name")
        # Validate everything before anything is written.
        people = range(len(trip.people))

        def person(value):
            check(type(value) is int and value in people, "unknown person")
            return value

        expenses, payments = [], []
        for e in data["expenses"]:
            check(e["mode"] in MODES, "bad split")
            check(e["category"] in CATEGORIES, "bad category")
            weights = {person(p): parse_decimal(w) for p, w in e["split"]}
            check(len(weights) == len(e["split"]), "person listed twice")
            expense = Expense(
                person(e["payer"]), amount(e["amount"]), currency(e["currency"]),
                parse_decimal(e["rate"]), day(e["date"]), text(e["title"]),
                e["category"], text(e["note"], 20000), e["mode"], weights,
                e["automatic"] is True)
            check(expense.rate > 0, "bad rate")
            check(expense.currency != trip.currency or expense.rate == 1, "bad rate")
            check(convert(expense.amount, expense.currency, trip.currency,
                          expense.rate) <= MAX_MINOR, "bad amount")
            check(check_split(expense) is None, "split does not add up")
            expenses.append(expense)
        for p in data["payments"]:
            payment = Payment(person(p["from"]), person(p["to"]),
                              amount(p["amount"]), day(p["date"]))
            check(payment.sender != payment.receiver, "bad repayment")
            payments.append(payment)

        self.save_trip(trip)
        ids = [p.id for p in trip.people]
        try:
            for e in expenses:
                e.payer = ids[e.payer]
                e.weights = {ids[p]: w for p, w in e.weights.items()}
            self.save_expenses(trip.id, expenses)
            for p in payments:
                p.sender, p.receiver = ids[p.sender], ids[p.receiver]
                self.add_payment(trip.id, p)
        except Exception:
            self.delete_trip(trip.id)
            raise
        return trip.id
