# Ruuvi Sensors

A read-only Sailfish OS client that shows every Ruuvi sensor in your Ruuvi Cloud account on one screen.

![Main page](screenshots/main.jpg)
![Detail page](screenshots/detail.jpg)

Main page (one card per sensor) and detail page (one sensor over 7 days).

Ruuvi Sensors uses the [Ruuvi Cloud User API](https://ruuvi.com/gwdocs/), not a local Ruuvi Gateway, so no
gateway is needed. Nothing is sent to your sensors and nothing changes in your Ruuvi account.
Not affiliated with Ruuvi Innovations. Sensor data is theirs, this app is mine.

[Ruuvi Station](https://ruuvi.com/) is the better choice for alert configuration, calibration editing
or history export. Ruuvi Sensors is for seeing a whole account at a glance.

## Features

| Area | What |
|---|---|
| Readings | Temperature, humidity and pressure; CO₂, light and particle / VOC / NOx for Ruuvi Air |
| Graphs | 24 h graph on each card; any field over 24 h or 7 d in the detail view |
| Status | Alerts (labelled ALERT, not only coloured), calibration state, shared sensors |
| Diagnostics | Signal strength, gateway, data format |

## Install

Download `harbour-ruuvi-sensors-<version>-1.noarch.rpm` from
[Releases](https://github.com/jussirantala/harbour-ruuvi-sensors/releases) and install it on the phone:

```
devel-su rpm -Uvh harbour-ruuvi-sensors-0.2.1-1.noarch.rpm
```

The package is `noarch` (QML, Python and translations only), so one RPM works on aarch64, armv7hl and
i486. The RPM pulls in `sailfishsilica-qt5`, `libsailfishapp-launcher` and
`pyotherside-qml-plugin-python3-qt5`.

### Build

With the Sailfish SDK on a PC (mb2 only packages files, no compiler is involved):

```
mb2 -t SailfishOS-4.6.0.13-aarch64 build
```

The RPM lands in `RPMS/`. CI builds the same way in the coderus Platform SDK Docker image.

## Usage

Sign in with the email of your Ruuvi account and the 4-character code Ruuvi sends to it. Alternatively,
paste an existing Ruuvi Cloud User API access token ("Or use an access token").

The token, account email and last downloaded sensor data are stored in
`~/.local/share/harbour-ruuvi-sensors/harbour-ruuvi-sensors/`, every file with mode 0600. "Sign out" in
Settings deletes the token and cached data on the phone; the session stays in your Ruuvi account until
it expires. If Ruuvi rejects the token (HTTP 401), the app forgets it and asks you to sign in again.

### Behaviour

| Situation | Behaviour |
|---|---|
| Foreground | Latest values fetched at start, then every 5 minutes |
| Background (cover visible) | Polling continues every 5 minutes while the app is running |
| Offline or server error | Last data stays on screen marked CACHED; retry after 1 minute; data older than 1 hour is marked STALE |
| Rate limited (HTTP 429) | Pauses for 5 minutes and shows until when |
| "24 h graph on cards" on | Each sensor's history fetched at most every 30 minutes |
| Detail page | Fetches 24 h or 7 days on demand |
| Calibration | Offsets from Ruuvi Station applied by default; can be switched off in Settings (card graphs are rebuilt right away) |
| Timeouts | Requests time out after 15 s; reads are retried twice, the sign-in code request and code check are not (a repeat would mail a second code or use up the code) |

### Demo mode

To try the UI without an account, create an empty file named `DEMO` in
`~/.local/share/harbour-ruuvi-sensors/harbour-ruuvi-sensors/` and start the app. Outside sailjail,
`RUUVI_SENSORS_DEMO=1` in the environment also works. Demo mode shows fixture sensors built from the format
documentation test vectors, makes no network requests, and keeps its data in a `demo/` subdirectory.
Delete the file to return to the real account.

## Known limits

- Cards show at most a 24 h graph; older history is only on the detail page.
- The Ruuvi Gateway local API is not used (it needs a gateway and no login).
- Alert configuration and calibration are read, never written.
- Free-plan sensors have no history; the card says so instead of drawing a graph.
- Temperatures are shown in °C only.

### Ruuvi Cloud API

What the app uses, as documented by Ruuvi.

| Item | Details |
|---|---|
| Endpoints on `https://network.ruuvi.com` | `POST /register` (`{"email"}`); `GET /verify?token=&email=` returning `accessToken` and `email`; `GET /user`; `GET /sensors-dense?measurements=true&alerts=true&sharedToMe=true`; `GET /get?sensor=&since=&limit=&sort=desc&mode=sparse` (history) |
| Response envelope | `{"result": "success", "data": …}` or `{"result": "error", "error", "code", "sub_code"}` |
| Error codes | `ER_UNAUTHORIZED`, `ER_THROTTLED`, `ER_SUB_INVALID_CODE`, `ER_SUB_CODE_USED`, `ER_SUB_CODE_EXPIRED`, `ER_SUB_TOO_MANY_ATTEMPTS` |
| Sensor fields | `sensor`, `name`, `owner`, `offsetTemperature` (°C), `offsetHumidity` (%RH), `offsetPressure` (Pa), `subscription.maxHistoryDays`, `alerts[]` (`type`, `min`, `max`, `enabled`, `triggered`, `triggeredAt`, `description`; pressure limits in Pa) |
| Measurement fields | `timestamp` (Unix seconds), `data` (raw advertisement as hex), `rssi`, `gwmac` |
| Not documented | How many points `mode=sparse` returns; the server's maximum `limit` |

Unexpected shapes and missing fields are tolerated (the value shows as "—" instead of crashing), but a
renamed field still shows up as missing data. To check the raw answers:

```
python3 python/client.py --token-file FILE dump
```

## Development

All network work and decoding happen in Python; QML only draws and keeps state. Charts are `Repeater` +
`Rectangle` bars, which is what Qt 5.6 on the device allows.

| Path | What |
|---|---|
| `qml/` | Silica UI, ES5-only (Qt 5.6), no QtCharts or Canvas |
| `translations/` | Qt `.ts` sources (English template + Finnish); compiled to `.qm` at package build |
| `python/decode.py` | RAWv2 (05), Cut-RAWv2 (C5), Format 6 (06), Extended v1 (E1) |
| `python/cards.py` | Sensor → display-ready dict, calibration, bucketing |
| `python/client.py` | Bearer auth, one request at a time, retry rules |
| `python/backend.py` | PyOtherSide bridge, state machine, on-phone cache, demo data |
| `rpm/` | Spec for the Sailfish SDK |
| `.githooks/` | `pre-commit` (runs tests) and `commit-msg` (checks the subject line) |
| `.github/workflows/` | `ci.yml`, `commit-lint.yml`, `pr-title.yml` |

### Tests

```
python3 -m unittest discover -s python
```

Plain Python 3 (3.11 on the phone), no network, no Qt. Coverage: decoders (Ruuvi format documentation
test vectors, invalid / "not available" values, short and odd payloads), card formatting with
missing or malformed API fields, the HTTP client against a fake opener, and the backend state machine
(sign-in, offline, rate limit, expired token, sign-out, file permissions).

### CI and releases

`ci.yml` runs the unit tests and a lint job (actionlint over the workflows, `python3 -m compileall`)
on every push and pull request. Pushing a tag `v<version>` (it must match `Version:` in the spec) also
builds the RPM in the Sailfish OS 4.6.0.13 Platform SDK image and publishes a GitHub Release with the
RPM attached:

```
git tag v0.2.1 && git push origin v0.2.1
```

## Contributing

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/):
`<type>(<optional scope>): <summary>`. Types: `feat`, `fix`, `docs`, `test`, `refactor`, `perf`,
`build`, `ci`, `chore`, `revert`. Add `!` after the type for a breaking change (see `AGENTS.md`).

Enable the local hooks once per clone:

```
git config core.hooksPath .githooks
```

`pre-commit` runs the unit tests and blocks a failing commit; `commit-msg` rejects a subject line that
is not a Conventional Commit.

CI checks on every pull request and on pushes to `main`:

| Check | What |
|---|---|
| `lint` | actionlint over `.github/workflows`, `python3 -m compileall` |
| `test` | Unit tests |
| `commit-lint` | commitlint (`@commitlint/config-conventional`, `commitlint.config.js`) on each new non-merge commit |
| `pr-title` | Pull request title is a Conventional Commit |

Third-party actions are pinned by commit SHA.

## License

PolyForm Noncommercial 1.0.0: you may use, change and share this for any noncommercial purpose - your
own phone, research, teaching, a club or a charity. You may not sell it, put it to commercial use, or
sublicense it. Code taken from elsewhere keeps its own license.

<https://polyformproject.org/licenses/noncommercial/1.0.0>
