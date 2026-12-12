import json

import pytest

from pandawa.cli import main


@pytest.fixture
def plan_file(tmp_path, monkeypatch):
    path = tmp_path / "plan.json"
    monkeypatch.setenv("PANDAWA_FILE", str(path))
    return path


def run(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_init_and_status(plan_file, capsys):
    code, out, _ = run(capsys, "init", "Debut", "--date", "2027-01-16", "--location", "Bandung", "--budget", "1.5jt")
    assert code == 0 and plan_file.exists()
    data = json.loads(plan_file.read_text())
    assert data["budget"] == 1_500_000 and data["tz"] == "Asia/Jakarta"
    code, out, _ = run(capsys, "status")
    assert code == 0 and "Debut" in out and "Rp 1.500.000" in out


def test_init_refuses_to_overwrite_without_force(plan_file, capsys):
    run(capsys, "init", "One", "--date", "2027-01-16")
    code, _, err = run(capsys, "init", "Two", "--date", "2027-01-16")
    assert code == 1 and "already exists" in err
    code, _, _ = run(capsys, "init", "Two", "--date", "2027-01-16", "--force")
    assert code == 0 and json.loads(plan_file.read_text())["name"] == "Two"


def test_unknown_city_needs_coordinates(plan_file, capsys):
    code, _, err = run(capsys, "init", "X", "--location", "Atlantis")
    assert code == 1 and "--lat" in err
    code, _, _ = run(capsys, "init", "X", "--location", "Atlantis", "--lat", "-6", "--lon", "106", "--tz", "WIB")
    assert code == 0


def test_bad_date_is_a_clean_error(plan_file, capsys):
    code, _, err = run(capsys, "init", "X", "--date", "16-01-2027")
    assert code == 1 and "YYYY-MM-DD" in err


def test_commands_without_a_plan_explain_how_to_start(plan_file, capsys):
    code, _, err = run(capsys, "shot", "list")
    assert code == 1 and "pandawa init" in err


def test_shot_lifecycle(plan_file, capsys):
    run(capsys, "init", "S", "--date", "2027-01-16")
    run(capsys, "shot", "add", "Hero", "--light", "golden", "--minutes", "20")
    run(capsys, "shot", "add", "Detail")
    code, out, _ = run(capsys, "shot", "list")
    assert "Hero" in out and "Detail" in out and "35 min" in out
    run(capsys, "shot", "done", "1")
    assert json.loads(plan_file.read_text())["shots"][0]["done"] is True
    run(capsys, "shot", "done", "1", "--undo")
    assert json.loads(plan_file.read_text())["shots"][0]["done"] is False
    run(capsys, "shot", "rm", "1")
    code, _, _ = run(capsys, "shot", "add", "Another")
    assert [s["id"] for s in json.loads(plan_file.read_text())["shots"]] == [2, 3]
    code, _, err = run(capsys, "shot", "rm", "99")
    assert code == 1 and "no shot with id 99" in err


def test_rejects_bad_light_and_minutes(plan_file, capsys):
    run(capsys, "init", "S", "--date", "2027-01-16")
    with pytest.raises(SystemExit):
        main(["shot", "add", "X", "--light", "neon"])
    with pytest.raises(SystemExit):
        main(["shot", "add", "X", "--minutes", "0"])


def test_gear_and_budget(plan_file, capsys):
    run(capsys, "init", "G", "--date", "2027-01-16", "--budget", "1jt")
    run(capsys, "gear", "add", "Wig", "--category", "costume")
    run(capsys, "gear", "pack", "1")
    _, out, _ = run(capsys, "gear", "list")
    assert "[x]" in out and "Still to pack: 0" in out
    run(capsys, "budget", "add", "Rental", "300k", "--paid")
    run(capsys, "budget", "add", "Photographer", "900k")
    _, out, _ = run(capsys, "budget", "list")
    assert "OVER BUDGET" in out and "Rp 1.200.000" in out
    code, _, err = run(capsys, "budget", "add", "Oops", "lots")
    assert code == 1 and "can't read amount" in err


def test_starter_then_schedule_and_export(plan_file, capsys, tmp_path):
    run(capsys, "init", "Debut", "--date", "2027-01-16", "--location", "Bandung", "--starter")
    code, out, _ = run(capsys, "schedule", "--travel", "30")
    assert code == 0 and "Golden hour starts" in out and "Travel to location" in out
    target = tmp_path / "callsheet.md"
    code, out, _ = run(capsys, "export", "--out", str(target))
    text = target.read_text()
    assert code == 0 and text.startswith("# Debut") and "## Shot list" in text and "## Gear" in text


def test_sun_works_without_a_plan(plan_file, capsys):
    code, out, _ = run(capsys, "sun", "--date", "2027-03-21")
    assert code == 0 and "Golden hour (evening)" in out


def test_python_dash_m_entry_point(plan_file):
    import os
    import subprocess
    import sys
    from pathlib import Path

    src = str(Path(__file__).resolve().parents[1] / "src")
    env = {**os.environ, "PYTHONPATH": src}
    result = subprocess.run([sys.executable, "-m", "pandawa", "--version"], capture_output=True, text=True, env=env)
    assert result.returncode == 0 and "pandawa" in result.stdout
