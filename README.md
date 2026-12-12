# Pandawa

A command-line photoshoot planner. Keep your shot list, costume and gear checklist, and budget in one file, and let Pandawa build a shoot-day timeline around golden hour and blue hour for your location and date.

Built for planning a first cosplay shoot, but it works for any photoshoot. No dependencies: it needs only Python 3.9+.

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

`done`, `pack` and `pay` accept several IDs and an `--undo` flag.

Amounts understand how people type them: `300k`, `750rb`, `1.5jt`, `2m`, `2500000`, `Rp 2.500.000`.

Your plan lives in `./pandawa.json`. Use `pandawa -f other.json ...` or set `PANDAWA_FILE` to keep one file per shoot. Timezones can be `Asia/Jakarta`, `WIB`, `WITA`, `WIT` or an offset like `+07:00`.

## How the schedule works

- **Golden hour** is when the sun is between 4 degrees below and 6 degrees above the horizon (the PhotoPills definition, also used by the `astral` library). **Blue hour** is 4 to 6 degrees below.
- Shots marked `golden` start when golden hour starts, `blue` shots follow in blue hour, and `any` shots are placed before (evening) or after (morning) so they don't use up the best light.
- Prep (makeup, wig, costume check) is scheduled before the first shot, with optional travel before that.
- Near the equator golden hour is short, often 40 to 50 minutes. Pandawa warns you when your golden-hour shots run past it, so you can trim or move shots to `any`.
- Sun times use the NOAA solar approximation, good to about a minute. Treat them as planning times and arrive early.

## Development

```bash
python -m pytest
```

## Ideas for later

Weather check for the shoot day, moodboard links per shot, a shared call sheet as PDF, and per-shot photographer notes.
