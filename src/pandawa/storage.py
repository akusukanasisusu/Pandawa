"""Load and save a plan as a JSON file (one plan per file)."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Optional

from .models import Plan

DEFAULT_FILE = "pandawa.json"
ENV_VAR = "PANDAWA_FILE"


class PlanError(Exception):
    """A problem with the plan file that the user can fix."""


def resolve_path(explicit: Optional[str]) -> Path:
    return Path(explicit or os.environ.get(ENV_VAR) or DEFAULT_FILE)


def load(path: Path) -> Plan:
    if not path.exists():
        raise PlanError(f"no plan found at {path}. Create one with: pandawa init \"My Shoot\"")
    try:
        return Plan.from_dict(json.loads(path.read_text(encoding="utf-8")))
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        raise PlanError(f"{path} isn't a valid plan file ({exc})") from exc


def save(plan: Plan, path: Path) -> None:
    """Write atomically so a crash can't leave a half-written plan."""
    path = path.resolve()  # write through symlinks instead of replacing them
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        mode = path.stat().st_mode & 0o777
    else:
        umask = os.umask(0)
        os.umask(umask)
        mode = 0o666 & ~umask
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".pandawa-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(plan.to_dict(), handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.chmod(tmp, mode)  # mkstemp creates files as 0600
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
