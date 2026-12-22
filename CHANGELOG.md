# Changelog

All notable changes to Pandawa are listed here.

## Unreleased

## 0.2.0 - 2026-12-22

- Fix crashes on huge amounts, extreme dates or durations, unreadable or unwritable paths, and malformed plan files.
- Reject invalid plan values (light, minutes, coordinates, timezone offsets), and `--lat` without `--lon`.
- Escape user text in the call sheet and strip control characters from loaded plans.
- Keep file permissions and symlinks when saving; `export --out` can no longer overwrite the plan.
- Repeated IDs in `done`, `pack`, `pay` and `rm` are counted once.
- CI token is read-only.
- Standalone app: `Pandawa.exe` is a single file you double-click to open the dashboard, with no Python or terminal needed. It is built on Windows and attached to each GitHub release.
- `pandawa serve`: a web dashboard with the day drawn against golden and blue hour, shot, gear and budget checklists, a sun-time explorer and call sheet copy or download. Standard library only, light and dark themes, works on phones.

## 0.1.0 - 2026-12-12

First release.

- Shot list, gear and costume checklist, and budget tracking.
- Golden hour, blue hour, sunrise and sunset times for any date and place, with a few Indonesian cities built in.
- Shoot-day schedule that places each shot in the light it needs, with prep, travel and wrap time and warnings when shots overrun the light.
- Markdown call sheet export.
- Amounts accept `300k`, `1.5jt`, `Rp 2.500.000` and similar.
- Works on Windows, macOS and Linux with Python 3.9 or newer.
