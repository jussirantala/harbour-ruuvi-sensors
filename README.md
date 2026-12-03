# Ruuvisail

One screen for all of them: every Ruuvi sensor in your Ruuvi Cloud account,
on a Sailfish OS phone.

- temperature, humidity and pressure for every sensor
- CO₂, light and the particle / VOC / NOx readings for Ruuvi Air
- a 24 hour graph on each card, and any field over 24 h or 7 d in the detail view
- alerts (with the word ALERT, not only a colour), calibration state, shared sensors
- signal strength, gateway and data format for diagnostics

It is read-only. Nothing is sent to your sensors and nothing changes in your
Ruuvi account.

Ruuvisail talks to the [Ruuvi Cloud User API](https://ruuvi.com/gwdocs/),
not to a local Ruuvi Gateway, so it works without a gateway at home. You sign
in with the email of your Ruuvi account and the 4-character code Ruuvi sends
to it, or you paste an existing access token.

## Why a separate app

[Ruuvi Station](https://ruuvi.com/) is the official app and is a better choice
when you want alert configuration, calibration editing or history export.
Ruuvisail is for the opposite case: you have a dozen sensors and want the
whole account at a glance, without pairing a gateway and without an
interactive map.

Not affiliated with Ruuvi Innovations. Sensor data is theirs, this app is mine.

## Install

```
sudo rpm -Uvh harbour-ruuvisail-0.1.0-1.noarch.rpm
```

Or build it yourself (needs a C compiler and mb2; there is none on the phone):

```
mb2 -t SailfishOS-4.6.0.13-aarch64 build
```

The package is `noarch`: it is QML and Python only.

Requirements: `sailfishsilica-qt5`, `pyotherside-qml-plugin-python3-qt5`.

## Sign in

Open the app and choose the email of your Ruuvi account, then enter the
characters of the confirmation code Ruuvi sends you. The token is stored in
the app's own data directory with mode 0600. "Sign out" forgets it on the
phone; the session stays in your Ruuvi account until it expires.

To see the UI without an account, put an empty file named `DEMO` in
`~/.local/share/harbour-ruuvisail/harbour-ruuvisail/`. It shows fixture
sensors from the format documentation, with no network access.

## Screens

Main page, one card per sensor:
![Main page](screenshots/main.jpg)

Detail page, one sensor over 7 days:
![Detail page](screenshots/detail.jpg)

## Layout

| Path | What |
|---|---|
| `qml/` | Silica UI, ES5-only (Qt 5.6), no QtCharts or Canvas |
| `python/decode.py` | RAWv2 (05), Cut-RAWv2 (C5), BLE4 (06), Extended v1 (E1) |
| `python/cards.py` | sensor → display-ready dict, calibration, bucketing |
| `python/client.py` | Bearer auth, one request at a time, retry rules |
| `python/backend.py` | PyOtherSide bridge, state machine, on-phone cache |
| `rpm/` | spec for the Sailfish SDK |

All network work and all decoding happen in Python; QML only draws and keeps
state. Charts are `Repeater` + `Rectangle` bars, which is what Qt 5.6 on this
device allows.

## Tests

```
cd python && python3 -m unittest test_decode test_cards test_client test_backend
```

40 tests, no network. The decoder test vectors are the ones from the Ruuvi
format documentation.

## Known limits

- Up to 24 h graph per card; older history is only on the detail page.
- Ruuvi Gateway local API is not used (that needs a gateway and no login).
- The User API is rate limited; the app waits out the pause and says so.
- Alert configuration and calibration are read here, never written.
- Free-plan sensors have no history; the card says so instead of drawing a graph.

## License

PolyForm Noncommercial 1.0.0: you may use, change and share this for any
noncommercial purpose - your own phone, research, teaching, a club or a charity.
You may not sell it, put it to commercial use, or sublicense it. Code taken
from elsewhere keeps its own license.

<https://polyformproject.org/licenses/noncommercial/1.0.0>
