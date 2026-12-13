import json
import os
import sys

import pytest

from pandawa.cli import main

BASE = {"name": "n", "date": "2027-01-16", "location": "l", "lat": -6, "lon": 106, "tz": "WIB"}


@pytest.fixture
def plan_file(tmp_path, monkeypatch):
    path = tmp_path / "plan.json"
    monkeypatch.setenv("PANDAWA_FILE", str(path))
    assert main(["init", "T", "--date", "2027-01-16"]) == 0
    return path


@pytest.mark.parametrize(
    "argv",
    [
        ["init", "x", "--force", "--budget", "9" * 400 + "jt"],
        ["init", "x", "--force", "--lat", "nan", "--lon", "1"],
        ["init", "x", "--force", "--lat", "-6"],
        ["init", "x", "--force", "--tz", "+99:00"],
        ["sun", "--date", "0001-01-01", "--tz", "WIB"],
        ["export", "--out", "."],
    ],
)
def test_bad_input_is_a_clean_error(plan_file, capsys, argv):
    main(["shot", "add", "Hero"])
    before = plan_file.read_text()
    assert main(argv) == 1
    assert "error:" in capsys.readouterr().err
    assert plan_file.read_text() == before


@pytest.mark.parametrize("option", ["--prep", "--travel", "--wrap"])
def test_huge_durations_are_rejected(plan_file, option):
    with pytest.raises(SystemExit):
        main(["schedule", option, "999999999999"])


@pytest.mark.parametrize(
    "change",
    [
        {"shots": 5},
        {"shots": [1]},
        {"lat": "1"},
        {"lat": 200},
        {"date": "soon"},
        {"shots": [{"id": 1, "title": "t", "light": "Golden"}]},
        {"shots": [{"id": 1, "title": "t", "minutes": "5"}]},
    ],
)
def test_malformed_plan_is_a_clean_error(plan_file, capsys, change):
    plan_file.write_text(json.dumps({**BASE, **change}))
    assert main(["status"]) == 1
    assert "isn't a valid plan file" in capsys.readouterr().err


def test_call_sheet_escapes_user_text(plan_file, capsys):
    main(["shot", "add", "a|b\n# injected <img>\x1b[31m"])
    capsys.readouterr()
    assert main(["export"]) == 0
    out = capsys.readouterr().out
    assert "a\\|b # injected &lt;img&gt;" in out
    assert "\x1b" not in out and "\n# injected" not in out


def test_export_cannot_overwrite_the_plan(plan_file):
    main(["shot", "add", "Hero"])
    before = plan_file.read_text()
    assert main(["export", "--out", str(plan_file)]) == 1
    assert plan_file.read_text() == before


def test_repeated_ids_count_once(plan_file, capsys):
    main(["shot", "add", "Hero"])
    assert main(["shot", "rm", "1", "1"]) == 0
    assert "Removed 1 shot" in capsys.readouterr().out


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions and symlinks")
def test_save_keeps_permissions_and_symlinks(plan_file, tmp_path):
    os.chmod(plan_file, 0o640)
    link = tmp_path / "link.json"
    link.symlink_to(plan_file)
    assert main(["-f", str(link), "shot", "add", "Hero"]) == 0
    assert link.is_symlink() and "Hero" in plan_file.read_text()
    assert plan_file.stat().st_mode & 0o777 == 0o640
