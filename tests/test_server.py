import json
import threading
import urllib.error
import urllib.request

import pytest

from pandawa.server import handle, make_server


@pytest.fixture
def path(tmp_path):
    return tmp_path / "plan.json"


def call(path, method, url, body=None):
    status, payload, ctype = handle(method, url, body or {}, path)
    return status, json.loads(payload) if ctype.startswith("application/json") else payload.decode()


def create(path, **extra):
    body = {"name": "Debut", "date": "2027-01-16", "location": "Bandung", "budget": "1.5jt", "starter": True}
    body.update(extra)
    return call(path, "POST", "/api/plan", body)


def test_no_plan_yet(path):
    status, data = call(path, "GET", "/api/plan")
    assert status == 200 and data["exists"] is False and "Bandung" in data["cities"]


def test_create_and_state(path):
    assert create(path)[0] == 201
    status, data = call(path, "GET", "/api/plan")
    assert status == 200 and data["plan"]["budget"] == 1_500_000 and data["plan"]["tz"] == "Asia/Jakarta"
    assert len(data["shots"]) == 7 and len(data["gear"]) == 12
    assert data["sun"]["goldenEvening"]["start"] == "17:43"
    assert data["schedule"]["slots"][0]["kind"] == "prep"
    assert data["budgetSummary"]["remainingText"] == "Rp 1.500.000"


def test_create_refuses_overwrite_unless_forced(path):
    create(path)
    assert create(path)[0] == 409
    assert create(path, name="Second", force=True)[0] == 201
    assert call(path, "GET", "/api/plan")[1]["plan"]["name"] == "Second"


def test_unknown_city_needs_coordinates(path):
    status, data = create(path, location="Atlantis")
    assert status == 400 and "latitude" in data["error"]
    assert create(path, location="Atlantis", lat=-6.9, lon=107.6, tz="WIB")[0] == 201


def test_shot_lifecycle(path):
    create(path)
    status, data = call(path, "POST", "/api/shots", {"title": "Rooftop", "light": "blue", "minutes": 12})
    assert status == 201
    shot_id = data["id"]
    assert call(path, "PATCH", f"/api/shots/{shot_id}", {"done": True})[0] == 200
    shots = call(path, "GET", "/api/plan")[1]["shots"]
    assert [s for s in shots if s["id"] == shot_id][0]["done"] is True
    assert call(path, "DELETE", f"/api/shots/{shot_id}")[0] == 200
    assert call(path, "DELETE", f"/api/shots/{shot_id}")[0] == 404


@pytest.mark.parametrize("body", [{"title": ""}, {"title": "x", "light": "neon"}, {"title": "x", "minutes": 0}, {"title": "x", "minutes": True}])
def test_bad_shots_are_rejected(path, body):
    create(path)
    assert call(path, "POST", "/api/shots", body)[0] == 400


def test_gear_and_expenses(path):
    create(path)
    assert call(path, "POST", "/api/gear", {"name": "Wig cap", "category": "costume", "qty": 2})[0] == 201
    assert call(path, "POST", "/api/gear", {"name": "x", "category": "nope"})[0] == 400
    status, data = call(path, "POST", "/api/expenses", {"label": "Photographer", "amount": "500k", "paid": True})
    assert status == 201
    state = call(path, "GET", "/api/plan")[1]
    assert state["expenses"][0]["amountText"] == "Rp 500.000"
    assert state["budgetSummary"]["paid"] == 500_000 and state["budgetSummary"]["remaining"] == 1_000_000
    assert call(path, "POST", "/api/expenses", {"label": "x", "amount": "lots"})[0] == 400


def test_edit_plan_and_city_change(path):
    create(path)
    assert call(path, "PATCH", "/api/plan", {"location": "Makassar", "date": "2027-02-01"})[0] == 200
    plan = call(path, "GET", "/api/plan")[1]["plan"]
    assert plan["tz"] == "Asia/Makassar" and plan["date"] == "2027-02-01"
    assert call(path, "PATCH", "/api/plan", {"date": "tomorrow"})[0] == 400


def test_schedule_options_and_empty_schedule(path):
    create(path, starter=False)
    data = call(path, "GET", "/api/plan")[1]
    assert data["schedule"] is None and "no pending shots" in data["scheduleError"]
    call(path, "POST", "/api/shots", {"title": "A", "light": "golden"})
    morning = call(path, "GET", "/api/plan?session=morning&travel=20")[1]["schedule"]
    assert morning["session"] == "morning" and morning["slots"][0]["label"] == "Travel to location"
    assert call(path, "GET", "/api/plan?session=noon")[0] == 400
    assert call(path, "GET", "/api/plan?prep=-5")[0] == 400


def test_export_and_sun(path):
    create(path)
    status, text = call(path, "GET", "/api/export")
    assert status == 200 and text.startswith("# Debut")
    status, sun = call(path, "GET", "/api/sun?date=2027-03-01")
    assert status == 200 and sun["date"] == "2027-03-01"


def test_user_text_is_returned_verbatim_not_interpreted(path):
    create(path)
    call(path, "POST", "/api/shots", {"title": "<img src=x onerror=alert(1)>"})
    titles = [s["title"] for s in call(path, "GET", "/api/plan")[1]["shots"]]
    assert "<img src=x onerror=alert(1)>" in titles


@pytest.fixture
def live(path):
    server = make_server(path, "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def fetch(url, method="GET", data=None, headers=None):
    req = urllib.request.Request(url, method=method, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(req) as res:
            return res.status, res.read(), dict(res.headers)
    except urllib.error.HTTPError as err:
        return err.code, err.read(), dict(err.headers)


def test_serves_static_files_with_security_headers(live):
    for route in ("/", "/app.js", "/app.css", "/favicon.svg"):
        status, body, headers = fetch(live + route)
        assert status == 200 and body
        assert headers["X-Content-Type-Options"] == "nosniff" and "default-src 'self'" in headers["Content-Security-Policy"]


def test_rejects_foreign_host_and_cross_site_writes(live, path):
    assert fetch(live + "/api/plan", headers={"Host": "evil.example"})[0] == 403
    body = json.dumps({"name": "x"}).encode()
    status, _, _ = fetch(live + "/api/plan", "POST", body, {"Content-Type": "application/json", "Origin": "http://evil.example"})
    assert status == 403 and not path.exists()
    status, _, _ = fetch(live + "/api/plan", "POST", body, {"Content-Type": "text/plain"})
    assert status == 415 and not path.exists()


def test_roundtrip_over_http(live, path):
    body = json.dumps({"name": "Live", "date": "2027-01-16", "location": "Jakarta"}).encode()
    assert fetch(live + "/api/plan", "POST", body, {"Content-Type": "application/json"})[0] == 201
    status, raw, _ = fetch(live + "/api/plan")
    assert status == 200 and json.loads(raw)["plan"]["name"] == "Live"
    assert fetch(live + "/nope")[0] == 404
