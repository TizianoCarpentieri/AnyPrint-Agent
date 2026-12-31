"""Exercise real printer changes without touching the workstation or contacting hardware."""
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from u1tools import cli, paths, profile
from u1tools.doctor import _flattened_profiles_status
from u1tools.profiles_flatten import sync_profiles
from u1tools.routing import route


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("U1_PROFILE_PATH", str(tmp_path / ".u1" / "profile.json"))
    monkeypatch.setattr("u1tools.discover.detect_slicers", lambda: {})
    monkeypatch.setattr(profile, "repo_root", lambda: tmp_path)

    def invoke(*args, ok=True):
        rc = cli.main(list(args))
        data = json.loads(capsys.readouterr().out)
        assert data["ok"] is ok and rc == (0 if ok else 1), data
        return data

    return invoke


def test_onboarding_and_two_identical_machines(run, tmp_path):
    initial = run("discover")
    assert initial["profile"]["active_id"] is None
    assert not initial["library"]["printers"] and not (tmp_path / ".u1").exists()
    run("profile", "set", "--nozzle", "0.6", ok=False)
    first = run("init", "--preset", "fdm-generic", "--key", "left", "--slicer", "prusaslicer",
                "--name", "Left machine", "--material", "PLA", "--material", "PETG")
    notes = Path(first["library"]["printers"][0]["notes"])
    notes.write_text("official manual + dated observation", encoding="utf-8")
    run("profile", "set", "--nozzle", "0.6")
    run("init", "--preset", "fdm-generic", "--key", "right", "--bed", "200,200,170")
    items = run("profile", "list")
    assert items["active"] == "right" and len(items["printers"]) == 2
    assert run("profile", "show")["profile"]["bed_mm"] == [200, 200, 170]
    run("init", "--preset", "prusa-mk4", "--key", "left", ok=False)
    run("init", "--preset", "snapmaker-u1", ok=False)
    assert run("profile", "list")["active"] == "right"
    run("profile", "use", "left")
    active = run("profile", "show")["profile"]
    assert active["materials"] == ["PLA", "PETG"] and active["nozzle_mm"] == 0.6
    assert active["slicer"]["type"] == "prusaslicer"
    assert notes.read_text(encoding="utf-8").startswith("official manual")
    index = Path(items["index"]).read_text(encoding="utf-8")
    assert "Active: left" in index and "(right/notes.md)" in index
    assert run("discover")["library"]["active"] == "left"


def test_legacy_round_trip_and_network_isolation(run, monkeypatch, tmp_path):
    path = tmp_path / ".u1" / "profile.json"
    path.parent.mkdir()
    original = profile.load_preset("snapmaker-u1", ROOT).to_dict()
    original.pop("key")
    path.write_text(json.dumps(original), encoding="utf-8")
    for name in ("PRINTER_HOST", "PRINTER_CAMERA_URL", "PRINTER_API_KEY", "U1_ORCA_MACHINE",
                 "U1_ORCA_PROCESS", "U1_ORCA_FILAMENT"):
        monkeypatch.setenv(name, "legacy")
    monkeypatch.setenv("PRINTER_PORT", "8888")
    assert run("profile", "list")["active"] == "default"
    run("init", "--preset", "klipper-generic", "--key", "lab-a", "--port", "7126")
    active = profile.load_profile(tmp_path)[0]
    assert active.effective_host() == active.effective_api_key() == active.effective_camera_url() == ""
    assert active.effective_port() == 7126
    monkeypatch.setenv("ANYPRINT_LAB_A_API_KEY", "key-a")
    assert active.effective_api_key() == "key-a"
    flattened = _flattened_profiles_status(tmp_path, active)
    assert not (flattened["machine"] or flattened["process"] or flattened["filaments"])
    run("profile", "use", "default")
    assert run("profile", "show")["effective"]["host"] == "legacy"
    assert run("profile", "show")["profile"]["id"] == "snapmaker-u1"


@pytest.mark.parametrize("key", ["../lab", "CON", "nul", "x/y", "x.y", "unknown"])
def test_invalid_or_missing_key_preserves_active(run, key):
    run("init", "--preset", "fdm-generic", "--key", "desk")
    run("profile", "use", key, ok=False)
    assert run("profile", "list")["active"] == "desk"


def test_gui_only_route_never_substitutes_another_slicer(monkeypatch):
    monkeypatch.setattr(paths, "detect_slicers", lambda: {
        "snapmaker-orca": {"path": "wrong.exe", "cli_slice_capable": True}})
    assert paths.which_slicer("prusaslicer", strict=True) == (None, None)
    status = {"profile": {"configured": True, "autonomy_level": 0, "slicer_type": "prusaslicer"},
              "tiers": {"mesh_edit": True}, "slicer": None}
    result = route("mesh", status, need_slice=True)
    assert not result["ready"]
    assert "slicer_manual" in [a["id"] for a in result["missing_actions"]]
    assert "--install-slicer" not in str(result)


def test_separate_sync_directories(run, tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    for kind, name in [("machine", "Lab 0.4"), ("process", "Standard Lab"), ("filament", "PLA")]:
        (source / f"{kind}.json").write_text(json.dumps(
            {"name": name, "type": kind, "instantiation": "true", "filament_density": ["1.24"]}))
    for key in ["left", "right"]:
        run("init", "--preset", "fdm-generic", "--key", key, "--name", "Lab")
        report = sync_profiles(root=tmp_path, source_dirs=[source])
        assert report["ok"], report
        assert Path(report["machine"]).parent.name == key
    assert not (tmp_path / ".env").exists()
    run("profile", "use", "left")
    assert Path(run("profile", "show")["profile"]["slicer"]["machine_profile"]).parent.name == "left"
    run("profile", "set", "--slicer", "cura")
    slicer = run("profile", "show")["profile"]["slicer"]
    assert not any(slicer[k] for k in ("bin", "machine_profile", "process_profile", "filament_profiles"))
