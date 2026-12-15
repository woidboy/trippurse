# SPDX-License-Identifier: GPL-3.0-or-later

"""Dividing expenses, working out balances and settling up."""

import zlib
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction

from .money import convert

EQUAL, SHARES, PERCENT, EXACT = "equal", "shares", "percent", "exact"
MODES = (EQUAL, SHARES, PERCENT, EXACT)

CATEGORIES = ("food", "drinks", "groceries", "lodging", "transport",
              "activities", "shopping", "other")


@dataclass
class Person:
    name: str
    ratio: Decimal = Decimal(1)
    id: int | None = None


@dataclass
class Trip:
    name: str
    currency: str
    people: list = field(default_factory=list)
    # None means ratios apply to every category.
    ratio_categories: tuple | None = None
    id: int | None = None

    def person(self, person_id):
        return next(p for p in self.people if p.id == person_id)

    def uses_ratio(self, category):
        return self.ratio_categories is None or category in self.ratio_categories


@dataclass
class Expense:
    payer: int
    amount: int
    currency: str
    rate: Decimal
    date: str
    title: str = ""
    category: str = "other"
    note: str = ""
    mode: str = EQUAL
    # Person id -> shares, percent or minor units, depending on the mode.
    # Only the people who take part are listed.
    weights: dict = field(default_factory=dict)
    # True while the split follows the trip's ratios untouched.
    automatic: bool = True
    id: int | None = None


@dataclass
class Payment:
    """A repayment between two people, in the trip's currency."""
    sender: int
    receiver: int
    amount: int
    date: str
    id: int | None = None


def allocate(total, weights, seed=0):
    """Divide whole units by weight; the parts always add up to `total`.

    Leftover units go to the largest remainders. Ties are rotated by `seed`
    so that the same person does not collect every spare cent.
    """
    weight_sum = sum((Fraction(w) for w in weights.values()), Fraction(0))
    if weight_sum <= 0 or any(w < 0 for w in weights.values()):
        raise ValueError("weights must be positive")
    parts, remainders = {}, {}
    for key, weight in weights.items():
        exact = total * Fraction(weight) / weight_sum
        parts[key] = exact.__floor__()
        remainders[key] = exact - parts[key]
    keys = list(weights)
    offset = seed % len(keys)
    rotated = keys[offset:] + keys[:offset]
    rotated.sort(key=lambda k: remainders[k], reverse=True)
    for key in rotated[:total - sum(parts.values())]:
        parts[key] += 1
    return parts


def _seed(expense):
    return zlib.crc32(f"{expense.date}:{expense.amount}".encode())


def check_split(expense):
    """Return (kind, difference) if the split does not add up, else None."""
    total = sum(expense.weights.values(), Decimal(0))
    if not expense.weights:
        return "nobody", 0
    if expense.mode == PERCENT and total != 100:
        return "percent", 100 - total
    if expense.mode == EXACT and total != expense.amount:
        return "exact", int(expense.amount - total)
    if total <= 0:
        return "zero", 0
    return None


def shares_in_expense_currency(expense):
    return allocate(expense.amount, expense.weights, _seed(expense))


def main_amount(expense, trip):
    return convert(expense.amount, expense.currency, trip.currency, expense.rate)


def shares_in_trip_currency(expense, trip):
    return allocate(main_amount(expense, trip), expense.weights, _seed(expense))


def default_split(trip, category, person_ids):
    """The mode and weights an expense gets when nobody changes them."""
    people = [p for p in trip.people if p.id in person_ids]
    if trip.uses_ratio(category) and any(p.ratio != 1 for p in people) \
            and any(p.ratio > 0 for p in people):
        return SHARES, {p.id: p.ratio for p in people}
    return EQUAL, {p.id: Decimal(1) for p in people}


@dataclass
class Balance:
    paid: int = 0
    share: int = 0
    sent: int = 0
    received: int = 0

    @property
    def net(self):
        """Positive: gets money back. Negative: owes money."""
        return self.paid - self.share + self.sent - self.received


def balances(trip, expenses, payments):
    result = {p.id: Balance() for p in trip.people}
    for expense in expenses:
        result[expense.payer].paid += main_amount(expense, trip)
        for person_id, part in shares_in_trip_currency(expense, trip).items():
            result[person_id].share += part
    for payment in payments:
        result[payment.sender].sent += payment.amount
        result[payment.receiver].received += payment.amount
    return result


# Finding the fewest payments takes 2^n steps, so bigger groups are only
# solved approximately (at most one payment per person, minus one).
EXACT_LIMIT = 14


def settle(nets):
    """Return [(sender, receiver, amount)] that brings everyone to zero."""
    open_ = [(key, net) for key, net in nets.items() if net]
    if sum(net for _, net in open_) != 0:
        raise ValueError("balances do not add up to zero")
    result = []
    for group in _zero_groups(open_):
        result += _settle_group(group)
    return result


def _zero_groups(items):
    """Split into as many groups as possible that each sum to zero.

    A group of k people needs k - 1 payments, so more groups means fewer
    payments overall.
    """
    n = len(items)
    if n == 0:
        return []
    if n > EXACT_LIMIT:
        return [items]
    size = 1 << n
    sums, best, last = [0] * size, [0] * size, [0] * size
    for mask in range(1, size):
        low = (mask & -mask).bit_length() - 1
        sums[mask] = sums[mask & (mask - 1)] + items[low][1]
        top, choice = -1, 0
        for i in range(n):
            if mask >> i & 1 and best[mask ^ (1 << i)] > top:
                top, choice = best[mask ^ (1 << i)], i
        best[mask] = top + (sums[mask] == 0)
        last[mask] = choice
    groups, current, mask = [], [], size - 1
    while mask:
        if sums[mask] == 0 and current:
            groups.append(current)
            current = []
        current.append(items[last[mask]])
        mask ^= 1 << last[mask]
    groups.append(current)
    return groups


def _settle_group(items):
    nets, result = dict(items), []
    while nets:
        sender = min(nets, key=nets.get)
        receiver = max(nets, key=nets.get)
        amount = min(-nets[sender], nets[receiver])
        result.append((sender, receiver, amount))
        for key, change in ((sender, amount), (receiver, -amount)):
            nets[key] += change
            if nets[key] == 0:
                del nets[key]
    return result
