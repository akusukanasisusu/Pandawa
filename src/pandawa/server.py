"""The local web dashboard: a small JSON API plus static files, standard library only.

`pandawa serve` starts this on your own computer. The plan stays in the same
JSON file the command line uses, so the terminal and the dashboard always agree.
"""

from __future__ import annotations

import json
import re
import threading
import webbrowser
from datetime import date, datetime, time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from . import starter
from .export import render_markdown
from .fmt import budget_summary, hhmm, money
from .models import GEAR_CATEGORIES, LIGHTS, Expense, GearItem, Plan, Shot
from .money import parse_amount
from .places import CITIES, lookup
from .schedule import SESSIONS, Slot, build_schedule
from .storage import PlanError, load, save
from .sun import SunTimes, Window, compute, get_tz

WEB_DIR = Path(__file__).parent / "web"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/favicon.svg": ("favicon.svg", "image/svg+xml"),
}
MAX_BODY = 1_000_000
_LOCK = threading.Lock()


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


Response = Tuple[int, bytes, str]


# ------------------------------------------------------------- validation

def _text(body: Dict[str, Any], key: str, limit: int = 200) -> str:
    value = body.get(key, "")
    if not isinstance(value, str):
        raise ApiError(f"{key} must be text")
    return value.strip()[:limit]


def _int(value: Any, name: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool):
        raise ApiError(f"{name} must be a whole number")
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        value = int(value)
    if not isinstance(value, int):
        raise ApiError(f"{name} must be a whole number")
    if not minimum <= value <= maximum:
        raise ApiError(f"{name} must be between {minimum} and {maximum}")
    return value


def _amount(value: Any, name: str = "amount") -> int:
    if isinstance(value, bool):
        raise ApiError(f"{name} must be a number")
    if isinstance(value, (int, float)):
        if value < 0:
            raise ApiError(f"{name} can't be negative")
        return int(round(value))
    if isinstance(value, str):
        try:
            return parse_amount(value)
        except ValueError as exc:
            raise ApiError(str(exc)) from None
    raise ApiError(f"{name} must be a number")


def _bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise ApiError(f"{name} must be true or false")
    return value


def _iso_date(value: Any) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ApiError(f"bad date {value!r}, use YYYY-MM-DD") from None


def _tz(name: str) -> str:
    try:
        get_tz(name)
    except ValueError as exc:
        raise ApiError(str(exc)) from None
    return name


def _float(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ApiError(f"{name} must be a number")
    try:
        return float(value)
    except ValueError:
        raise ApiError(f"{name} must be a number") from None


# -------------------------------------------------------------- item kinds

def _shot_fields(body: Dict[str, Any], creating: bool) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key in ("title", "pose", "angle", "lens", "ref"):
        if key in body:
            out[key] = _text(body, key)
    if creating and not out.get("title"):
        raise ApiError("a shot needs a title")
    if "title" in out and not out["title"]:
        raise ApiError("a shot needs a title")
    if "minutes" in body:
        out["minutes"] = _int(body["minutes"], "minutes", 1, 1440)
    if "light" in body:
        if body["light"] not in LIGHTS:
            raise ApiError(f"light must be one of {', '.join(LIGHTS)}")
        out["light"] = body["light"]
    if "done" in body:
        out["done"] = _bool(body["done"], "done")
    return out


def _gear_fields(body: Dict[str, Any], creating: bool) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if "name" in body:
        out["name"] = _text(body, "name")
    if creating and not out.get("name"):
        raise ApiError("a gear item needs a name")
    if "name" in out and not out["name"]:
        raise ApiError("a gear item needs a name")
    if "category" in body:
        if body["category"] not in GEAR_CATEGORIES:
            raise ApiError(f"category must be one of {', '.join(GEAR_CATEGORIES)}")
        out["category"] = body["category"]
    if "qty" in body:
        out["qty"] = _int(body["qty"], "qty", 1, 999)
    if "packed" in body:
        out["packed"] = _bool(body["packed"], "packed")
    return out


def _expense_fields(body: Dict[str, Any], creating: bool) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    if "label" in body:
        out["label"] = _text(body, "label")
    if creating and not out.get("label"):
        raise ApiError("an expense needs a label")
    if "label" in out and not out["label"]:
        raise ApiError("an expense needs a label")
    if "amount" in body:
        out["amount"] = _amount(body["amount"])
    elif creating:
        raise ApiError("an expense needs an amount")
    if "paid" in body:
        out["paid"] = _bool(body["paid"], "paid")
    return out


KINDS: Dict[str, Tuple[str, type, Callable[[Dict[str, Any], bool], Dict[str, Any]], str]] = {
    "shots": ("shots", Shot, _shot_fields, "shot"),
    "gear": ("gear", GearItem, _gear_fields, "gear item"),
    "expenses": ("expenses", Expense, _expense_fields, "expense"),
}


# ----------------------------------------------------------------- state

def _minute(moment: Optional[datetime], midnight: datetime) -> Optional[int]:
    return int((moment - midnight).total_seconds() // 60) if moment else None


def _point(moment: Optional[datetime], midnight: datetime) -> Optional[Dict[str, Any]]:
    if moment is None:
        return None
    return {"text": hhmm(moment), "min": _minute(moment, midnight)}


def _window(win: Window, midnight: datetime) -> Optional[Dict[str, Any]]:
    if win is None:
        return None
    return {
        "start": hhmm(win[0]),
        "end": hhmm(win[1]),
        "startMin": _minute(win[0], midnight),
        "endMin": _minute(win[1], midnight),
    }


def _sun_payload(times: SunTimes) -> Dict[str, Any]:
    midnight = datetime.combine(times.day, time(), tzinfo=times.tz)
    return {
        "date": times.day.isoformat(),
        "sunrise": _point(times.sunrise, midnight),
        "solarNoon": _point(times.solar_noon, midnight),
        "sunset": _point(times.sunset, midnight),
        "blueMorning": _window(times.blue_morning, midnight),
        "goldenMorning": _window(times.golden_morning, midnight),
        "goldenEvening": _window(times.golden_evening, midnight),
        "blueEvening": _window(times.blue_evening, midnight),
    }


def _slot_payload(slot: Slot, midnight: datetime) -> Dict[str, Any]:
    match = re.match(r"#(\d+) ", slot.label) if slot.kind == "shoot" else None
    return {
        "start": hhmm(slot.start),
        "end": hhmm(slot.end),
        "startMin": _minute(slot.start, midnight),
        "endMin": _minute(slot.end, midnight),
        "minutes": slot.minutes,
        "label": re.sub(r"^#\d+ ", "", slot.label) if match else slot.label,
        "kind": slot.kind,
        "shotId": int(match.group(1)) if match else None,
    }


def _schedule_options(query: Dict[str, str]) -> Dict[str, Any]:
    session = query.get("session", "evening")
    if session not in SESSIONS:
        raise ApiError(f"session must be one of {', '.join(SESSIONS)}")
    return {
        "session": session,
        "prep": _int(query.get("prep", 90), "prep", 0, 600),
        "travel": _int(query.get("travel", 0), "travel", 0, 600),
        "wrap": _int(query.get("wrap", 30), "wrap", 0, 600),
    }


def _plan_payload(plan: Plan) -> Dict[str, Any]:
    return {
        "name": plan.name,
        "date": plan.date,
        "dateLabel": plan.day.strftime("%A, %d %B %Y"),
        "location": plan.location,
        "lat": plan.lat,
        "lon": plan.lon,
        "tz": plan.tz,
        "character": plan.character,
        "budget": plan.budget,
        "budgetText": money(plan, plan.budget) if plan.budget else "",
        "currency": plan.currency,
    }


def build_state(plan: Plan, path: Path, query: Dict[str, str]) -> Dict[str, Any]:
    options = _schedule_options(query)
    times = compute(plan.day, plan.lat, plan.lon, get_tz(plan.tz))
    midnight = datetime.combine(plan.day, time(), tzinfo=times.tz)

    schedule: Optional[Dict[str, Any]] = None
    schedule_error: Optional[str] = None
    try:
        slots, warnings = build_schedule(plan, times, options["session"], options["prep"], options["travel"], options["wrap"])
        schedule = dict(options)
        schedule["slots"] = [_slot_payload(s, midnight) for s in slots]
        schedule["warnings"] = warnings
    except ValueError as exc:
        schedule_error = str(exc)

    planned, paid, to_pay, remaining = budget_summary(plan)
    days_left = (plan.day - date.today()).days
    when = "today" if days_left == 0 else f"in {days_left} days" if days_left > 0 else f"{-days_left} days ago"
    return {
        "exists": True,
        "file": str(path),
        "plan": _plan_payload(plan),
        "daysLeft": days_left,
        "when": when,
        "shots": [dict(vars(s)) for s in plan.shots],
        "gear": [dict(vars(g)) for g in plan.gear],
        "expenses": [dict(vars(e), amountText=money(plan, e.amount)) for e in plan.expenses],
        "progress": {
            "shotsDone": sum(s.done for s in plan.shots),
            "shotsTotal": len(plan.shots),
            "gearPacked": sum(g.packed for g in plan.gear),
            "gearTotal": len(plan.gear),
            "minutesLeft": sum(s.minutes for s in plan.shots if not s.done),
        },
        "budgetSummary": {
            "planned": planned,
            "paid": paid,
            "toPay": to_pay,
            "remaining": remaining,
            "over": bool(plan.budget) and remaining < 0,
            "plannedText": money(plan, planned),
            "paidText": money(plan, paid),
            "toPayText": money(plan, to_pay),
            "remainingText": money(plan, remaining),
        },
        "sun": _sun_payload(times),
        "schedule": schedule,
        "scheduleError": schedule_error,
        "options": {
            "lights": list(LIGHTS),
            "categories": list(GEAR_CATEGORIES),
            "sessions": list(SESSIONS),
            "cities": sorted(name.title() for name in CITIES),
        },
    }


# --------------------------------------------------------------- handlers

def _json(status: int, payload: Any) -> Response:
    return status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"


def _create_plan(body: Dict[str, Any], path: Path) -> Plan:
    if path.exists() and body.get("force") is not True:
        raise ApiError(f"{path.name} already exists", HTTPStatus.CONFLICT)
    name = _text(body, "name")
    if not name:
        raise ApiError("give your shoot a name")
    location = _text(body, "location") or "Jakarta"
    day = _iso_date(body["date"]) if body.get("date") else date.today()
    lat, lon, tz = body.get("lat"), body.get("lon"), _text(body, "tz")
    if lat in (None, "") or lon in (None, ""):
        city = lookup(location)
        if not city:
            raise ApiError(f"don't know {location!r}. Pick a known city, or enter latitude, longitude and timezone")
        lat, lon = city[0], city[1]
        tz = tz or city[2]
    lat, lon = _float(lat, "latitude"), _float(lon, "longitude")
    if not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ApiError("latitude must be -90..90 and longitude -180..180")
    plan = Plan(
        name=name,
        date=day.isoformat(),
        location=location,
        lat=lat,
        lon=lon,
        tz=_tz(tz or "Asia/Jakarta"),
        character=_text(body, "character"),
        budget=_amount(body["budget"], "budget") if body.get("budget") not in (None, "") else 0,
        currency=(_text(body, "currency", 8) or "IDR").upper(),
    )
    if body.get("starter") is True:
        for title, pose, angle, lens, minutes, light in starter.SHOTS:
            plan.shots.append(Shot(plan.next_id(plan.shots), title, pose, angle, lens, minutes, light))
        for gear_name, category, qty in starter.GEAR:
            plan.gear.append(GearItem(plan.next_id(plan.gear), gear_name, category, qty))
    return plan


def _edit_plan(plan: Plan, body: Dict[str, Any]) -> None:
    if "name" in body:
        name = _text(body, "name")
        if not name:
            raise ApiError("give your shoot a name")
        plan.name = name
    if "date" in body:
        plan.date = _iso_date(body["date"]).isoformat()
    if "character" in body:
        plan.character = _text(body, "character")
    if "budget" in body:
        plan.budget = _amount(body["budget"], "budget") if body["budget"] not in (None, "") else 0
    if "currency" in body:
        plan.currency = (_text(body, "currency", 8) or "IDR").upper()
    if "location" in body:
        location = _text(body, "location")
        if not location:
            raise ApiError("location can't be empty")
        has_coords = body.get("lat") not in (None, "") and body.get("lon") not in (None, "")
        if not has_coords and location.lower() != plan.location.lower():
            city = lookup(location)
            if not city:
                raise ApiError(f"don't know {location!r}. Pick a known city, or enter latitude, longitude and timezone")
            plan.lat, plan.lon = city[0], city[1]
            if "tz" not in body or not body["tz"]:
                plan.tz = city[2]
        plan.location = location
    if body.get("lat") not in (None, "") and body.get("lon") not in (None, ""):
        lat, lon = _float(body["lat"], "latitude"), _float(body["lon"], "longitude")
        if not -90 <= lat <= 90 or not -180 <= lon <= 180:
            raise ApiError("latitude must be -90..90 and longitude -180..180")
        plan.lat, plan.lon = lat, lon
    if body.get("tz"):
        plan.tz = _tz(_text(body, "tz"))


def _find(items: List[Any], item_id: int, noun: str) -> Any:
    for item in items:
        if item.id == item_id:
            return item
    raise ApiError(f"no {noun} with id {item_id}", HTTPStatus.NOT_FOUND)


def handle(method: str, raw_path: str, body: Dict[str, Any], plan_path: Path) -> Response:
    """Route one API request. Pure of sockets, so tests can call it directly."""
    url = urlparse(raw_path)
    query = {k: v[0] for k, v in parse_qs(url.query).items()}
    path = url.path.rstrip("/") or "/"
    try:
        with _LOCK:
            return _route(method, path, query, body, plan_path)
    except ApiError as exc:
        return _json(exc.status, {"error": str(exc)})
    except PlanError as exc:
        status = HTTPStatus.NOT_FOUND if not plan_path.exists() else HTTPStatus.INTERNAL_SERVER_ERROR
        return _json(status, {"error": str(exc)})
    except ValueError as exc:
        return _json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})


def _route(method: str, path: str, query: Dict[str, str], body: Dict[str, Any], plan_path: Path) -> Response:
    if path == "/api/plan":
        if method == "GET":
            if not plan_path.exists():
                return _json(200, {"exists": False, "file": str(plan_path), "cities": sorted(n.title() for n in CITIES)})
            return _json(200, build_state(load(plan_path), plan_path, query))
        if method == "POST":
            plan = _create_plan(body, plan_path)
            save(plan, plan_path)
            return _json(201, {"ok": True})
        if method == "PATCH":
            plan = load(plan_path)
            _edit_plan(plan, body)
            save(plan, plan_path)
            return _json(200, {"ok": True})

    if path == "/api/sun" and method == "GET":
        existing = load(plan_path) if plan_path.exists() else None
        fallback = lookup("jakarta")
        assert fallback is not None
        lat = _float(query["lat"], "latitude") if "lat" in query else existing.lat if existing else fallback[0]
        lon = _float(query["lon"], "longitude") if "lon" in query else existing.lon if existing else fallback[1]
        tz_name = query.get("tz") or (existing.tz if existing else fallback[2])
        day = _iso_date(query["date"]) if "date" in query else existing.day if existing else date.today()
        times = compute(day, lat, lon, get_tz(_tz(tz_name)))
        return _json(200, _sun_payload(times))

    if path == "/api/export" and method == "GET":
        plan = load(plan_path)
        options = _schedule_options(query)
        times = compute(plan.day, plan.lat, plan.lon, get_tz(plan.tz))
        slots, warnings = build_schedule(plan, times, options["session"], options["prep"], options["travel"], options["wrap"])
        text = render_markdown(plan, times, slots, warnings, options["session"])
        return 200, text.encode("utf-8"), "text/markdown; charset=utf-8"

    match = re.fullmatch(r"/api/(shots|gear|expenses)(?:/(\d+))?", path)
    if match:
        attr, cls, clean, noun = KINDS[match.group(1)]
        item_id = int(match.group(2)) if match.group(2) else None
        plan = load(plan_path)
        items: List[Any] = getattr(plan, attr)
        if method == "POST" and item_id is None:
            fields = clean(body, True)
            item = cls(id=plan.next_id(items), **fields)
            items.append(item)
            save(plan, plan_path)
            return _json(201, {"ok": True, "id": item.id})
        if method == "PATCH" and item_id is not None:
            item = _find(items, item_id, noun)
            for key, value in clean(body, False).items():
                setattr(item, key, value)
            save(plan, plan_path)
            return _json(200, {"ok": True})
        if method == "DELETE" and item_id is not None:
            items.remove(_find(items, item_id, noun))
            save(plan, plan_path)
            return _json(200, {"ok": True})

    return _json(HTTPStatus.NOT_FOUND, {"error": "not found"})


# ------------------------------------------------------------ HTTP server

class _Handler(BaseHTTPRequestHandler):
    server_version = "Pandawa"
    protocol_version = "HTTP/1.1"

    plan_path: Path
    allowed_hosts: Optional[Tuple[str, ...]]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - signature set by the base class
        pass

    def _send(self, status: int, body: bytes, ctype: str, extra: Optional[Dict[str, str]] = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _guard(self) -> bool:
        """Refuse requests that didn't come from this dashboard (DNS rebinding and cross-site writes)."""
        host = self.headers.get("Host", "")
        if self.allowed_hosts is not None and host.rsplit(":", 1)[0].strip("[]") not in self.allowed_hosts:
            self._send(*_json(HTTPStatus.FORBIDDEN, {"error": "unexpected Host header"}))
            return False
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).netloc != host:
            self._send(*_json(HTTPStatus.FORBIDDEN, {"error": "cross-site request refused"}))
            return False
        return True

    def _dispatch(self) -> None:
        if not self._guard():
            return
        path = urlparse(self.path).path
        if self.command in ("GET", "HEAD") and path in STATIC_FILES:
            name, ctype = STATIC_FILES[path]
            try:
                self._send(200, (WEB_DIR / name).read_bytes(), ctype)
            except OSError:
                self._send(*_json(HTTPStatus.NOT_FOUND, {"error": "dashboard files are missing from this install"}))
            return
        if not path.startswith("/api/"):
            self._send(*_json(HTTPStatus.NOT_FOUND, {"error": "not found"}))
            return
        body: Dict[str, Any] = {}
        if self.command in ("POST", "PATCH"):
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                self._send(*_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "send JSON"}))
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self._send(*_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "request too large"}))
                return
            try:
                parsed = json.loads(self.rfile.read(length) or b"{}")
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._send(*_json(HTTPStatus.BAD_REQUEST, {"error": "that isn't valid JSON"}))
                return
            if not isinstance(parsed, dict):
                self._send(*_json(HTTPStatus.BAD_REQUEST, {"error": "expected a JSON object"}))
                return
            body = parsed
        status, payload, ctype = handle(self.command, self.path, body, self.plan_path)
        extra = None
        if ctype.startswith("text/markdown"):
            extra = {"Content-Disposition": 'attachment; filename="callsheet.md"'}
        self._send(status, payload, ctype, extra)

    do_GET = do_HEAD = do_POST = do_PATCH = do_DELETE = _dispatch


def make_server(plan_path: Path, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    loopback = host in ("127.0.0.1", "localhost", "::1")
    allowed = ("127.0.0.1", "localhost", "::1") if loopback else None
    handler = type("PandawaHandler", (_Handler,), {"plan_path": plan_path, "allowed_hosts": allowed})
    return ThreadingHTTPServer((host, port), handler)


def serve(plan_path: Path, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    try:
        server = make_server(plan_path, host, port)
    except OSError as exc:
        raise PlanError(f"can't start the dashboard on {host}:{port} ({exc.strerror or exc}). Try --port {port + 1}") from exc
    shown = "localhost" if host in ("127.0.0.1", "::1") else host
    url = f"http://{shown}:{server.server_address[1]}/"
    print(f"Pandawa dashboard running at {url}")
    print(f"Plan file: {plan_path.resolve()}")
    if handler_open := (host not in ("127.0.0.1", "localhost", "::1")):
        print("Heads up: anyone on your network who can reach this address can read and change your plan.")
    print("Press Ctrl+C to stop.")
    if open_browser and not handler_open:
        threading.Timer(0.4, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
