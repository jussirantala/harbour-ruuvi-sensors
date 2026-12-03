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

Download `harbour-ruuvisail-<version>-1.noarch.rpm` from the
[Releases](https://github.com/jussirantala/harbour-ruuvisail/releases) page and
install it on the phone:

```
devel-su rpm -Uvh harbour-ruuvisail-0.1.0-1.noarch.rpm
```

The package is `noarch`: it is QML and Python only, so the same RPM works on
aarch64, armv7hl and i486 devices.

Requirements (pulled in by the RPM): `sailfishsilica-qt5`,
`libsailfishapp-launcher`, `pyotherside-qml-plugin-python3-qt5`.

## Build

With the Sailfish SDK on a PC (no compiler is involved, mb2 only packages the
files):

```
mb2 -t SailfishOS-4.6.0.13-aarch64 build
```

The RPM lands in `RPMS/`. CI does the same in the coderus Platform SDK Docker
image, see below.

## Sign in

Open the app and enter the email of your Ruuvi account, then the 4-character
confirmation code Ruuvi sends to it. If you already have an access token for
the Ruuvi Cloud User API you can paste it instead ("Or use an access token").

The token, the account email and the last downloaded sensor data are stored
in the app's own data directory
(`~/.local/share/harbour-ruuvisail/harbour-ruuvisail/`), every file with mode
0600. "Sign out" in Settings deletes the token and the cached data on the
phone; the session stays in your Ruuvi account until it expires. When Ruuvi
rejects the token (HTTP 401) the app forgets it and asks you to sign in again.

## Behaviour

- Latest values are fetched when the app starts and then every 5 minutes while
  it is in the foreground; nothing is polled while it is in the background.
- Offline or server error: the last data stays on screen marked CACHED, a
  retry follows after 1 minute. Data older than an hour is marked STALE.
- Rate limited (HTTP 429): the app pauses for 5 minutes and says until when.
- With "24 h graph on cards" on, each sensor's history is fetched at most every
  30 minutes. The detail page fetches 24 h or 7 days on demand.
- Calibration offsets from Ruuvi Station are applied by default; Settings can
  switch that off.
- Network requests time out after 15 s; reads are retried twice, the sign-in
  code request is not (a repeat would mail a second code).

## Demo mode

To see the UI without an account, create an empty file named `DEMO` in
`~/.local/share/harbour-ruuvisail/harbour-ruuvisail/` and start the app (outside
sailjail, `RUUVISAIL_DEMO=1` in the environment works too). It shows fixture
sensors built from the format documentation test vectors and makes no network
requests. Its data is kept apart in a `demo/` subdirectory. Delete the file to
go back to the real account.

## Screens

Main page, one card per sensor:
![Main page](screenshots/main.jpg)

Detail page, one sensor over 7 days:
![Detail page](screenshots/detail.jpg)

## Layout

| Path | What |
|---|---|
| `qml/` | Silica UI, ES5-only (Qt 5.6), no QtCharts or Canvas |
| `python/decode.py` | RAWv2 (05), Cut-RAWv2 (C5), Format 6 (06), Extended v1 (E1) |
| `python/cards.py` | sensor → display-ready dict, calibration, bucketing |
| `python/client.py` | Bearer auth, one request at a time, retry rules |
| `python/backend.py` | PyOtherSide bridge, state machine, on-phone cache, demo data |
| `rpm/` | spec for the Sailfish SDK |
| `.githooks/` | pre-commit hook that runs the tests, commit-msg hook for commit messages |
| `.github/workflows/ci.yml` | lint + tests on every push, RPM + release on tags |
| `.github/workflows/commit-lint.yml`, `pr-title.yml` | Conventional Commits check on commits and PR titles |

All network work and all decoding happen in Python; QML only draws and keeps
state. Charts are `Repeater` + `Rectangle` bars, which is what Qt 5.6 on this
device allows.

## Tests

```
python3 -m unittest discover -s python
```

Plain Python 3 (3.11 on the phone), no network, no Qt. They cover the decoders
(the test vectors from the Ruuvi format documentation plus invalid / "not
available" values, short and odd payloads), the card formatting with missing or
malformed API fields, the HTTP client against a fake opener, and the backend
state machine (sign-in, offline, rate limit, expired token, sign-out, file
permissions).

Pre-commit hook that runs the tests and blocks a failing commit, and a commit-msg
hook that rejects a subject line that is not a Conventional Commit; install both
once per clone:
`git config core.hooksPath .githooks`

## CI and releases

`.github/workflows/ci.yml` runs the unit tests and a lint job (actionlint over the
workflows, `python3 -m compileall`) on every push and pull request.
Pushing a tag `v<version>` (it must match `Version:` in the spec) also builds
the RPM in the Sailfish OS 4.6.0.13 Platform SDK image and publishes a GitHub
Release with the RPM attached:

```
git tag v0.1.0 && git push origin v0.1.0
```

## Contributing

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/):
`<type>(<optional scope>): <summary>`, with type one of `feat`, `fix`, `docs`,
`test`, `refactor`, `perf`, `build`, `ci`, `chore`, `revert`, and `!` after the
type for a breaking change (see `AGENTS.md`).

Enable the local hooks once per clone with `git config core.hooksPath .githooks`:
`pre-commit` runs the unit tests, `commit-msg` checks the subject line.

CI checks on every pull request (and on pushes to `main`):

- `lint`: actionlint over `.github/workflows`, `python3 -m compileall`
- `test`: the unit tests
- `commit-lint`: commitlint (`@commitlint/config-conventional`, `commitlint.config.js`)
  on each new non-merge commit
- `pr-title`: the pull request title is a Conventional Commit

Third-party actions are pinned by commit SHA.

## Ruuvi Cloud API: what is assumed, not verified

The app has not yet been run against the live Ruuvi Cloud with a real account.
The following is taken from Ruuvi's documentation and is untested; expect fixes
after the first real sign-in:

- Endpoints on `https://network.ruuvi.com`: `POST /register` (`{"email"}`),
  `GET /verify?token=&email=` returning `accessToken` and `email`, `GET /user`,
  `GET /sensors-dense?measurements=true&alerts=true&sharedToMe=true`, and
  `GET /get?sensor=&since=&limit=&sort=desc&mode=sparse` for history.
- Response envelope `{"result": "success", "data": …}` /
  `{"result": "error", "error", "code", "sub_code"}`, and the codes
  `ER_UNAUTHORIZED`, `ER_THROTTLED`, `ER_SUB_INVALID_CODE`,
  `ER_SUB_CODE_USED`, `ER_SUB_CODE_EXPIRED`, `ER_SUB_TOO_MANY_ATTEMPTS`.
- Sensor fields `sensor`, `name`, `owner`, `offsetTemperature` (°C),
  `offsetHumidity` (%RH), `offsetPressure` (Pa), `subscription.maxHistoryDays`,
  `alerts[]` (`type`, `min`, `max`, `enabled`, `triggered`, `triggeredAt`,
  `description`; pressure limits in Pa), and measurements with `timestamp`
  (Unix seconds), `data` (raw advertisement as hex), `rssi`, `gwmac`.
- How many points `mode=sparse` returns and the server's maximum `limit`.

Unexpected shapes and missing fields are tolerated (the value shows as "—"
instead of crashing), but a renamed field would still show up as missing data.
`python3 python/client.py --token-file FILE dump` prints the raw answers for
checking.

## Known limits

- Up to 24 h graph per card; older history is only on the detail page.
- Ruuvi Gateway local API is not used (that needs a gateway and no login).
- Alert configuration and calibration are read here, never written.
- Free-plan sensors have no history; the card says so instead of drawing a graph.
- Temperatures are shown in °C only.

## License

PolyForm Noncommercial 1.0.0: you may use, change and share this for any
noncommercial purpose - your own phone, research, teaching, a club or a charity.
You may not sell it, put it to commercial use, or sublicense it. Code taken
from elsewhere keeps its own license.

<https://polyformproject.org/licenses/noncommercial/1.0.0>
