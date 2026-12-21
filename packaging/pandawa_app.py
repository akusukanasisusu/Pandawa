"""Double-click launcher for the Pandawa dashboard.

This is the entry point of the standalone app (Pandawa.exe on Windows). It starts
the dashboard on this computer, opens it in your browser and keeps running until
you close its window. Your plan is saved in a "Pandawa" folder in your home folder.

    Pandawa.exe             start the dashboard
    Pandawa.exe --selftest  check that the app works, then exit (used by the build)
"""

from __future__ import annotations

import http.client
import json
import os
import sys
import tempfile
import threading
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import List, Optional

from pandawa.server import make_server
from pandawa.storage import ENV_VAR

START_PORT = 8765
PORT_TRIES = 10


def plan_path() -> Path:
    explicit = os.environ.get(ENV_VAR)
    return Path(explicit) if explicit else Path.home() / "Pandawa" / "pandawa.json"


def _pandawa_on(port: int) -> bool:
    """True if a Pandawa dashboard is already answering on this port."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        conn.request("HEAD", "/")
        return conn.getresponse().getheader("Server", "").startswith("Pandawa")
    except OSError:
        return False
    finally:
        conn.close()


def _open_server(path: Path) -> ThreadingHTTPServer:
    for port in range(START_PORT, START_PORT + PORT_TRIES):
        try:
            return make_server(path, "127.0.0.1", port)
        except OSError:
            continue  # something else is using this port, try the next one
    return make_server(path, "127.0.0.1", 0)  # let the system pick


def run() -> int:
    for port in range(START_PORT, START_PORT + PORT_TRIES):
        if _pandawa_on(port):
            url = f"http://localhost:{port}/"
            print(f"Pandawa is already open at {url}")
            webbrowser.open(url)
            return 0

    path = plan_path()
    server = _open_server(path)
    url = f"http://localhost:{server.server_address[1]}/"
    print()
    print("  Pandawa is running.")
    print("  If your browser did not open by itself, go to this address:")
    print(f"      {url}")
    print()
    print("  Your plan is saved here:")
    print(f"      {path}")
    print()
    print("  Keep this window open while you use Pandawa. Close it to stop.")
    threading.Timer(0.6, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def _call(port: int, method: str, path: str, body: Optional[dict] = None) -> tuple:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        headers = {"Content-Type": "application/json"} if body is not None else {}
        conn.request(method, path, json.dumps(body) if body is not None else None, headers)
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


def selftest() -> int:
    """Start the server on a spare port with a throwaway plan and poke every layer."""
    server = make_server(Path(tempfile.mkdtemp()) / "pandawa.json", "127.0.0.1", 0)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    problems: List[str] = []
    try:
        for name in ("/", "/app.js", "/app.css", "/favicon.svg"):
            status, data = _call(port, "GET", name)
            if status != 200 or not data:
                problems.append(f"{name} (dashboard files): HTTP {status}")
        status, data = _call(port, "GET", "/api/plan")
        if status != 200 or json.loads(data).get("exists") is not False:
            problems.append(f"empty plan: HTTP {status}")
        status, _ = _call(
            port, "POST", "/api/plan",
            {"name": "Selftest", "location": "Bandung", "date": "2027-01-16", "starter": True},
        )
        if status != 201:
            problems.append(f"create plan: HTTP {status}")
        status, data = _call(port, "GET", "/api/plan")
        state = json.loads(data) if status == 200 else {}
        if not state.get("sun", {}).get("goldenEvening") or not state.get("schedule", {}).get("slots"):
            problems.append("sun times or schedule missing from the plan")
    except Exception as exc:  # report anything unexpected as a failure, not a crash
        problems.append(f"{type(exc).__name__}: {exc}")
    finally:
        server.shutdown()
        server.server_close()
    if problems:
        print("selftest FAILED")
        for problem in problems:
            print("  -", problem)
        return 1
    print("selftest ok")
    return 0


def main(argv: List[str]) -> int:
    if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)  # show messages straight away, even when redirected
    if "--selftest" in argv:
        return selftest()
    try:
        return run()
    except Exception as exc:
        print(f"\n  Something went wrong: {exc}")
        try:
            input("\n  Press Enter to close this window...")
        except (EOFError, OSError):
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
