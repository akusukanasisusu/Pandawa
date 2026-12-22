# Pandawa

[![CI](https://github.com/akusukanasisusu/Pandawa/actions/workflows/ci.yml/badge.svg)](https://github.com/akusukanasisusu/Pandawa/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A photoshoot planner with a CLI, web dashboard, and standalone Windows app. Keep your shot list, costume and gear checklist, and budget in one file, and let Pandawa build a shoot-day timeline around golden hour and blue hour for your location and date.

Built for planning a first cosplay shoot, but it works for any photoshoot. Needs only Python 3.9 or newer, on Windows, macOS or Linux, and no other packages (on Windows, pip adds the small `tzdata` package for you). See a finished [example call sheet](docs/example-callsheet.md).

## Download the app (no terminal)

Don't want to use a terminal? Download [**Pandawa.exe**](https://github.com/akusukanasisusu/Pandawa/releases/latest/download/Pandawa.exe) from the latest release and double-click it. The dashboard opens in your browser. There is nothing to install and no Python needed. Keep the black window open while you use Pandawa, and close it to stop.

Your plan is saved in a `Pandawa` folder in your home folder, for example `C:\Users\you\Pandawa\pandawa.json`.

The app isn't code-signed, so Windows may show a blue "Windows protected your PC" screen the first time. Click **More info**, then **Run anyway**.

## Install

```bash
git clone https://github.com/akusukanasisusu/Pandawa.git
cd Pandawa
pip install -e .          # gives you the `pandawa` command
# or run without installing:
PYTHONPATH=src python -m pandawa --help
```

## Quick start

```bash
# 1. Start a plan. Known cities fill in coordinates and timezone automatically.
pandawa init "Debut cosplay shoot" --date 2027-01-16 --location Bandung \
    --character "Your character" --budget 1.5jt --starter

# 2. Make it yours
pandawa shot add "Hero pose with prop" --light golden --minutes 20 --lens 35mm
pandawa gear add "Spare wig cap" --category costume
pandawa budget add "Costume rental" 300k --paid
pandawa budget add "Photographer" 500k

# 3. See the light and the timeline
pandawa sun
pandawa schedule --travel 30
pandawa schedule --session morning   # sunrise shoot instead

# 4. Track progress and share
pandawa shot done 1 2
pandawa gear pack 1 2 3
pandawa status
pandawa export --out callsheet.md    # send this to your photographer
```

`--starter` adds a beginner shot list (full-body, half-body, close-up, action pose, details, silhouette) and a gear checklist (wig, props, makeup, power bank and so on). Leave it off to start empty.

## Commands

| Command | What it does |
|---|---|
| `init NAME` | Create a plan (`--date`, `--location`, `--lat/--lon/--tz`, `--budget`, `--character`, `--starter`) |
| `status` | Days to go, shots done, gear packed, budget left |
| `shot add/list/done/rm` | Shot list. `--light any\|golden\|blue`, `--minutes`, `--pose`, `--angle`, `--lens`, `--ref` |
| `gear add/list/pack/rm` | Gear and costume checklist. `--category`, `--qty` |
| `budget add/list/pay/rm` | Expenses with a running total against your budget |
| `sun` | Sunrise, sunset, golden hour, blue hour (works without a plan too) |
| `schedule` | Timeline for the shoot day. `--session evening\|morning`, `--prep`, `--travel`, `--wrap` |
| `export` | Markdown call sheet with light times, timeline, shots, gear, budget |
| `serve` | Open the web dashboard (`--port`, `--host`, `--no-browser`) |

`done`, `pack` and `pay` accept several IDs and an `--undo` flag.

Amounts understand how people type them: `300k`, `750rb`, `1.5jt`, `2m`, `2500000`, `Rp 2.500.000`.

Your plan lives in `./pandawa.json`. Use `pandawa -f other.json ...` or set `PANDAWA_FILE` to keep one file per shoot. Timezones can be `Asia/Jakarta`, `WIB`, `WITA`, `WIT` or an offset like `+07:00`.

## Web dashboard

```bash
pandawa serve        # opens http://localhost:8765 in your browser
```

Everything the command line can do, in a calm, phone-friendly page: create a plan, see your day drawn against the sky (night, blue hour, golden hour, daylight), tick off shots and gear, track the budget, explore sun times for other dates, and copy or download the call sheet. It works on the same `pandawa.json` as the terminal, so you can mix both. Light and dark themes follow your system, with a button to switch.

- It needs no extra packages and makes no network requests.
- It listens on this computer only. `--host 0.0.0.0` lets your phone on the same Wi-Fi open it on shoot day, but then anyone on that network can change your plan.
- Use `-f other.json serve` to open a different plan.

## How the schedule works

- **Golden hour** is when the sun is between 4 degrees below and 6 degrees above the horizon (the PhotoPills definition, also used by the `astral` library). **Blue hour** is 4 to 6 degrees below.
- Shots marked `golden` start when golden hour starts, `blue` shots follow in blue hour, and `any` shots are placed before (evening) or after (morning) so they don't use up the best light.
- Prep (makeup, wig, costume check) is scheduled before the first shot, with optional travel before that.
- Near the equator golden hour is short, often 40 to 50 minutes. Pandawa warns you when your golden-hour shots run past it, so you can trim or move shots to `any`.
- Sun times use the NOAA solar approximation, good to about a minute. Treat them as planning times and arrive early.

## Project layout

```
src/pandawa/
  cli.py        command-line interface
  server.py     web dashboard: JSON API and static files
  web/          dashboard page (HTML, CSS, JavaScript)
  models.py     Plan, Shot, GearItem, Expense
  storage.py    load and save the JSON plan file
  sun.py        sunrise, sunset, golden and blue hour
  schedule.py   builds the shoot-day timeline
  export.py     Markdown call sheet
  money.py      "300k" / "1.5jt" parsing and Rp formatting
  places.py     built-in Indonesian cities
  starter.py    beginner shot list and gear checklist
packaging/
  pandawa.spec    PyInstaller spec for the standalone app
  pandawa_app.py  standalone Windows app entry point
.github/workflows/
  ci.yml        run tests and type checks on push and PR
  app.yml       build Pandawa.exe on release
tests/          pytest suite
docs/           example call sheet
```

## Development

```bash
pip install -e ".[dev]"
python -m pytest      # tests
python -m mypy        # type check
```

To build the standalone app yourself: `pip install -e . pyinstaller`, then `pyinstaller packaging/pandawa.spec`. It makes `dist/Pandawa.exe` on Windows, and the same one-file app for your own system elsewhere. Publishing a GitHub release builds `Pandawa.exe` on Windows and attaches it to the release.

CI runs both on Linux and Windows for every push. Changes are listed in the [changelog](CHANGELOG.md).

## Ideas for later

Weather check for the shoot day, moodboard links per shot, a shared call sheet as PDF, and per-shot photographer notes.

## License

[MIT](LICENSE)
