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


def test_subprocess_credential_scrubbing_and_pixal3d_p2_env(monkeypatch):
    from u1tools import trellis

    monkeypatch.setenv("ANYPRINT_LAB_A_API_KEY", "secret-lab-a")
    monkeypatch.setenv("PRINTER_API_KEY", "secret-legacy")
    monkeypatch.setenv("SNAPMAKER_U1_API_KEY", "secret-u1")
    monkeypatch.setenv("FAL_KEY", "secret-fal")
    monkeypatch.setenv("CUSTOM_AUTH_TOKEN", "secret-tok")
    monkeypatch.setenv("SAFE_TEST_FLAG", "keep-me")

    env_default = paths.sanitized_subprocess_env()
    for secret in ("ANYPRINT_LAB_A_API_KEY", "PRINTER_API_KEY", "SNAPMAKER_U1_API_KEY", "FAL_KEY", "CUSTOM_AUTH_TOKEN"):
        assert secret not in env_default
    assert env_default["SAFE_TEST_FLAG"] == "keep-me"

    env_cloud = paths.sanitized_subprocess_env(allow=("FAL_KEY",), strip_pythonpath=True)
    assert env_cloud["FAL_KEY"] == "secret-fal"
    assert "ANYPRINT_LAB_A_API_KEY" not in env_cloud
    assert "PYTHONPATH" not in env_cloud

    # trellis.runtime_env() (used by pixal3d_mv.py:639 and trellis helpers) must also strip all secrets.
    env_trellis = trellis.runtime_env()
    for secret in ("ANYPRINT_LAB_A_API_KEY", "PRINTER_API_KEY", "SNAPMAKER_U1_API_KEY", "FAL_KEY"):
        assert secret not in env_trellis


def test_named_printer_isolation_sync_archive_resilience_and_remove(run, monkeypatch, tmp_path):
    # 1. Named printer is isolated from legacy SLICER_BIN
    fake_legacy = tmp_path / "legacy_snapmaker_orca.exe"
    fake_legacy.write_text("stub", encoding="utf-8")
    monkeypatch.setenv("SLICER_BIN", str(fake_legacy))
    assert paths.which_slicer("snapmaker-orca", strict=True)[1] != fake_legacy

    # 2. Active and archived profile.json stay synchronized on profile set
    run("init", "--preset", "prusa-mk4", "--key", "desk", "--name", "Desk MK4", "--slicer", "prusaslicer")
    run("profile", "set", "--nozzle", "0.6")
    archived = json.loads((tmp_path / ".u1" / "printers" / "desk" / "profile.json").read_text(encoding="utf-8"))
    assert archived["nozzle_mm"] == 0.6

    # 3. Input validation: reject empty name, extruders=0, empty material, bad port; respect --slicer none on default
    run("profile", "set", "--name", "", ok=False)
    assert run("profile", "show")["profile"]["name"] == "Desk MK4"
    run("profile", "set", "--extruders", "0", ok=False)
    run("profile", "set", "--material", "  ", ok=False)
    run("profile", "set", "--port", "70000", ok=False)
    assert paths.which_slicer("none", strict=False) == (None, None)

    # 4. Corrupt sibling folder in .u1/printers/ does NOT crash discover or corrupt save_profile
    bad_dir = tmp_path / ".u1" / "printers" / "Bad_Folder"
    bad_dir.mkdir(parents=True)
    (bad_dir / "profile.json").write_text("{not-json", encoding="utf-8")
    disc = run("discover")
    assert disc["library"]["active"] == "desk"
    assert disc["library"]["invalid_entries"][0]["folder"] == "Bad_Folder"

    # 5. Switch emits invalidated reminder; profile show surfaces notes & api_key status; remove blocks active
    monkeypatch.setenv("ANYPRINT_LAB_API_KEY", "secret-lab-only")
    run("init", "--preset", "klipper-generic", "--key", "lab", "--name", "Lab Klipper", "--slicer", "orcaslicer")
    switched = run("profile", "use", "desk")
    assert switched["switched_from"] == "lab"
    assert "preflight" in switched["invalidated"]
    back = run("profile", "use", "lab")
    assert back["switched_from"] == "desk"
    shown = run("profile", "show")
    assert shown["notes_exists"] is True
    assert shown["effective"]["api_key_env"] == "ANYPRINT_LAB_API_KEY"
    assert shown["effective"]["api_key_configured"] is True
    assert "secret-lab-only" not in json.dumps(shown)

    # Missing host error on named printer must NOT suggest legacy PRINTER_HOST
    from u1tools.backends.moonraker import MoonrakerGenericBackend
    lab_obj = profile.load_profile(tmp_path)[0]
    err_msg = MoonrakerGenericBackend(lab_obj).status()["error"]
    assert "PRINTER_HOST" not in err_msg and "profile set --host" in err_msg

    # Safe removal: active fails, inactive succeeds
    run("profile", "remove", "lab", ok=False)
    removed = run("profile", "remove", "desk")
    assert removed["removed"] == "desk"
    assert [p["key"] for p in removed["printers"]] == ["lab"]

