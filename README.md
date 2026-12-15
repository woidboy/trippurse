# Trip Purse

Share expenses on a group trip and settle up at the end. Written in Python
with GTK 4 and libadwaita for GNOME 51, for desktops and Linux phones.

![Expenses of a trip](data/screenshots/expenses.png)

<p>
  <img src="data/screenshots/phone-split.png" width="270" alt="Splitting an expense on a phone">
  <img src="data/screenshots/phone-balances.png" width="270" alt="Balances on a phone">
</p>

## Features

- Expenses in any currency, with the exchange rate saved for each one. Enter
  your own rate, or the amount your card charged, if you like
- Split equally, by ratio, by percentage or by exact amounts, among everyone or
  only the people who took part
- A ratio per person for those who usually consume less, for all categories or
  only some, such as food and drinks
- Balances, and settling up with few payments
- Summaries as PDF, expenses as CSV, and trip files to pass a copy to others
- Works on phones from 360 px wide. Everything is stored on your device

## Install

Download the bundle from the newest run under
[Actions](https://github.com/woidboy/trippurse/actions), unpack it, and run:

```sh
flatpak install --user trip-purse-x86_64.flatpak   # or aarch64 on a phone
```

## Build and run with Flatpak

```sh
flatpak install flathub org.gnome.Sdk//51 org.gnome.Platform//51
flatpak-builder --user --install --force-clean _build build-aux/flatpak/io.github.woidboy.TripPurse.yml
flatpak run io.github.woidboy.TripPurse
```

Or open the folder in GNOME Builder and press Run.

Run the tests with `python3 -m pytest tests`.

## How amounts work

- Amounts are stored as whole minor units, such as cents. Parts always add up
  to the total; a spare cent goes to a person picked from the date and amount,
  so it is not always the same one.
- Every expense keeps its own exchange rate, so old balances never move.
  Suggested rates are the European Central Bank's reference rates. They are
  only downloaded when you pick a foreign currency.
- Settling up uses the fewest possible payments with up to 14 open balances,
  and at most one less than the number of people beyond that.

## Layout

- `src/core` calculations, storage and exchange rates, without any GTK
- `src/ui` Blueprint files
- `src/*.py` window, dialogs and PDF/CSV export

## AI disclosure

The code, icon and documentation were written with Claude, an AI model by
Anthropic, following woidboy's requirements and feedback.

## License

GPL-3.0-or-later
