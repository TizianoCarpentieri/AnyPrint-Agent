from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from u1tools import profiles_flatten  # noqa: E402
from u1tools.profile import PrinterProfile, save_profile  # noqa: E402
from u1tools.profiles_flatten import _select_profile, flatten_to_file, index_profile_dirs, sync_profiles  # noqa: E402


def _write_json(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def test_flatten_resolves_multi_level_inheritance(tmp_path):
    _write_json(
        tmp_path / "machine" / "fdm_machine_common.json",
        {"type": "machine", "name": "fdm_machine_common", "instantiation": "false", "gcode_flavor": "klipper", "max_temp": 260},
    )
    _write_json(
        tmp_path / "machine" / "u1_base.json",
        {"type": "machine", "name": "u1_base", "instantiation": "false", "inherits": "fdm_machine_common", "max_temp": 300, "extruders": 4},
    )
    leaf = _write_json(
        tmp_path / "machine" / "u1_04.json",
        {"type": "machine", "name": "Snapmaker U1 (0.4 nozzle)", "instantiation": "true", "inherits": "u1_base", "nozzle_diameter": ["0.4"]},
    )

    out = tmp_path / "flat" / "machine.json"
    res = flatten_to_file(leaf, out, [tmp_path])
    assert res["ok"] is True
    assert res["chain"] == ["fdm_machine_common", "u1_base", "Snapmaker U1 (0.4 nozzle)"]

    flat = json.loads(out.read_text(encoding="utf-8"))
    assert "inherits" not in flat
    assert flat["gcode_flavor"] == "klipper"
    assert flat["max_temp"] == 300
    assert flat["extruders"] == 4
    assert flat["nozzle_diameter"] == ["0.4"]


def test_flatten_detects_inheritance_cycle(tmp_path):
    a = _write_json(tmp_path / "a.json", {"type": "process", "name": "A", "inherits": "B"})
    _write_json(tmp_path / "b.json", {"type": "process", "name": "B", "inherits": "A"})
    res = flatten_to_file(a, tmp_path / "out.json", [tmp_path])
    assert res["ok"] is False
    assert "cycle" in res["error"].lower()


def test_flatten_guards_zero_filament_density(tmp_path):
    fil = _write_json(
        tmp_path / "bad_pla.json",
        {"type": "filament", "name": "Bad PLA", "instantiation": "true", "filament_density": ["0"]},
    )
    res_fail = flatten_to_file(fil, tmp_path / "fail.json", [tmp_path])
    assert res_fail["ok"] is False
    assert "filament_density=0" in res_fail["error"]

    res_fix = flatten_to_file(fil, tmp_path / "fixed.json", [tmp_path], fix_zero_density=True)
    assert res_fix["ok"] is True
    assert res_fix["warnings"]
    fixed = json.loads((tmp_path / "fixed.json").read_text(encoding="utf-8"))
    assert fixed["filament_density"] == ["1.24"]


def test_flatten_normalizes_unsupported_vendor_from_field(tmp_path):
    """Snapmaker Orca 2.4.3 CLI rejects vendor 'from' values such as 'Snapmaker' in PETG profiles."""
    petg = _write_json(
        tmp_path / "petg.json",
        {
            "type": "filament",
            "name": "Snapmaker PETG @U1 0.4 nozzle",
            "from": "Snapmaker",
            "instantiation": "true",
            "filament_density": ["1.27"],
        },
    )
    out = tmp_path / "flat_petg.json"
    res = flatten_to_file(petg, out, [tmp_path])
    assert res["ok"] is True, res
    assert any("from" in w.lower() and "system" in w.lower() for w in res["warnings"])
    flat = json.loads(out.read_text(encoding="utf-8"))
    assert flat["from"] == "system"

    # Standard 'from' values ('system', 'User') stay untouched without spurious warnings
    pla = _write_json(
        tmp_path / "pla.json",
        {
            "type": "filament",
            "name": "Generic PLA",
            "from": "system",
            "instantiation": "true",
            "filament_density": ["1.24"],
        },
    )
    res_pla = flatten_to_file(pla, tmp_path / "flat_pla.json", [tmp_path])
    assert res_pla["ok"] is True and res_pla["warnings"] == []
    assert json.loads((tmp_path / "flat_pla.json").read_text(encoding="utf-8"))["from"] == "system"


def test_sync_profiles_matches_and_saves_flattened(tmp_path, monkeypatch):
    src = tmp_path / "vendor"
    _write_json(src / "machine" / "common.json", {"type": "machine", "name": "common_m", "instantiation": "false", "gcode_flavor": "klipper"})
    _write_json(src / "machine" / "u1.json", {"type": "machine", "name": "Snapmaker U1 (0.4 nozzle)", "instantiation": "true", "inherits": "common_m"})
    _write_json(src / "process" / "p.json", {"type": "process", "name": "0.20 Standard @Snapmaker U1", "instantiation": "true", "layer_height": "0.20"})
    _write_json(src / "filament" / "f.json", {"type": "filament", "name": "Snapmaker PLA", "instantiation": "true", "filament_density": ["1.24"]})

    prof_file = tmp_path / ".u1" / "profile.json"
    monkeypatch.setenv("U1_PROFILE_PATH", str(prof_file))
    prof = PrinterProfile()
    res = sync_profiles(root=tmp_path, profile=prof, source_dirs=[src], save_to_profile=True)
    assert res["ok"] is True
    assert Path(res["machine"]).is_file()
    assert Path(res["process"]).is_file()
    assert len(res["filaments"]) == 1 and Path(res["filaments"][0]).is_file()
    assert "inherits" not in json.loads(Path(res["machine"]).read_text(encoding="utf-8"))
    assert (tmp_path / "profiles" / "local" / "snapmaker-u1" / "manifest.json").is_file()


def test_sync_profiles_reads_utf8_bom_snapmaker_orca_profiles(tmp_path, monkeypatch):
    """Snapmaker Orca 2.4.2 ships official U1 JSON profiles with UTF-8 BOM."""
    src = tmp_path / "vendor"
    (src / "machine").mkdir(parents=True)
    (src / "process").mkdir(parents=True)
    (src / "filament").mkdir(parents=True)

    (src / "machine" / "u1.json").write_text(
        json.dumps({"type": "machine", "name": "Snapmaker U1 (0.4 nozzle)", "instantiation": "true", "nozzle_type": "stainless_steel"}),
        encoding="utf-8-sig",
    )
    # Distractor without BOM (e.g. another printer) must NOT beat the real BOM U1 profile.
    (src / "process" / "m1.json").write_text(
        json.dumps({"type": "process", "name": "0.20mm Standard @M1", "instantiation": "true", "layer_height": "0.20"}),
        encoding="utf-8",
    )
    (src / "process" / "u1_020.json").write_text(
        json.dumps({"type": "process", "name": "0.20mm Standard @Snapmaker U1 (0.4 nozzle)", "instantiation": "true", "layer_height": "0.20"}),
        encoding="utf-8-sig",
    )
    # Abrasive specialty PLA-CF (shorter name) must NOT beat standard PLA on default sync.
    (src / "filament" / "pla_cf.json").write_text(
        json.dumps({"type": "filament", "name": "Snapmaker PLA-CF @U1 0.4 nozzle", "instantiation": "true", "filament_density": ["1.24"]}),
        encoding="utf-8-sig",
    )
    (src / "filament" / "pla_u1.json").write_text(
        json.dumps({"type": "filament", "name": "Snapmaker PLA Basic @U1 0.4 nozzle", "instantiation": "true", "filament_density": ["1.24"]}),
        encoding="utf-8-sig",
    )

    monkeypatch.setenv("U1_PROFILE_PATH", str(tmp_path / ".u1" / "profile.json"))
    res = sync_profiles(root=tmp_path, profile=PrinterProfile(), source_dirs=[src], save_to_profile=False)
    assert res["ok"] is True
    proc = json.loads(Path(res["process"]).read_text(encoding="utf-8"))
    assert proc["name"] == "0.20mm Standard @Snapmaker U1 (0.4 nozzle)"
    fil = json.loads(Path(res["filaments"][0]).read_text(encoding="utf-8"))
    assert fil["name"] == "Snapmaker PLA Basic @U1 0.4 nozzle"


def test_sync_profiles_enforces_machine_and_nozzle_and_asks_on_ambiguity(tmp_path, monkeypatch):
    src = tmp_path / "vendor"
    _write_json(src / "m04.json", {"type": "machine", "name": "Snapmaker U1 (0.4 nozzle)", "instantiation": "true"})
    _write_json(src / "m06.json", {"type": "machine", "name": "Snapmaker U1 (0.6 nozzle)", "instantiation": "true"})
    _write_json(src / "p_draft.json", {"type": "process", "name": "0.28mm Draft @Snapmaker U1", "instantiation": "true"})
    _write_json(src / "p_std06.json", {"type": "process", "name": "0.20mm Standard @Snapmaker U1 (0.6 nozzle)", "instantiation": "true"})
    _write_json(src / "f_gen.json", {"type": "filament", "name": "Generic PLA", "instantiation": "true", "filament_density": ["1.24"]})
    _write_json(src / "f_u1_06.json", {"type": "filament", "name": "Generic PLA @U1 0.6 nozzle", "instantiation": "true", "filament_density": ["1.24"]})

    monkeypatch.setenv("U1_PROFILE_PATH", str(tmp_path / ".u1" / "profile.json"))
    prof = PrinterProfile(key="lab", nozzle_mm=0.6, min_wall_mm=1.2)
    res = sync_profiles(root=tmp_path, profile=prof, source_dirs=[src], save_to_profile=False)
    assert res["ok"] is True, res
    assert res["details"]["machine"]["name"] == "Snapmaker U1 (0.6 nozzle)"
    assert res["details"]["process"]["name"] == "0.20mm Standard @Snapmaker U1 (0.6 nozzle)"
    assert res["details"]["filament"]["name"] == "Generic PLA @U1 0.6 nozzle"

    # Mismatched nozzle (0.8 requested when only 0.4/0.6 exist) must fail instead of falling back to 0.4
    prof_08 = PrinterProfile(key="lab", nozzle_mm=0.8, min_wall_mm=1.6)
    res_miss = sync_profiles(root=tmp_path, profile=prof_08, source_dirs=[src], save_to_profile=False)
    assert res_miss["ok"] is False and res_miss.get("needs_confirmation") is True

    # Two equal-score 0.6 nozzle machines must halt and request confirmation
    _write_json(src / "m06_hf.json", {"type": "machine", "name": "Snapmaker U1 HighFlow (0.6 nozzle)", "instantiation": "true"})
    res_amb = sync_profiles(root=tmp_path, profile=prof, source_dirs=[src], save_to_profile=False)
    assert res_amb["ok"] is False
    assert res_amb.get("needs_confirmation") is True
    assert "machine" in res_amb.get("ambiguous", {})
    assert len(res_amb["ambiguous"]["machine"]) == 2


def test_select_and_sync_reject_explicit_wrong_nozzle_on_06_printer(tmp_path, monkeypatch):
    """Explicit --machine/--process/--filament can resolve ambiguity, never override physical nozzle."""
    src = tmp_path / "vendor"
    _write_json(src / "m04.json", {"type": "machine", "name": "Snapmaker U1 (0.4 nozzle)", "instantiation": "true", "nozzle_diameter": ["0.4"]})
    _write_json(src / "m06.json", {"type": "machine", "name": "Snapmaker U1 (0.6 nozzle)", "instantiation": "true", "nozzle_diameter": ["0.6"]})
    _write_json(src / "p04.json", {"type": "process", "name": "0.20mm Standard @Snapmaker U1 (0.4 nozzle)", "instantiation": "true"})
    _write_json(src / "p06.json", {"type": "process", "name": "0.20mm Standard @Snapmaker U1 (0.6 nozzle)", "instantiation": "true"})
    _write_json(src / "f04.json", {"type": "filament", "name": "Generic PLA @U1 0.4 nozzle", "instantiation": "true", "filament_density": ["1.24"]})
    _write_json(src / "f06.json", {"type": "filament", "name": "Generic PLA @U1 0.6 nozzle", "instantiation": "true", "filament_density": ["1.24"]})

    entries = index_profile_dirs([src])["entries"]
    chosen, amb = _select_profile(
        entries,
        "machine",
        required_term="Snapmaker U1",
        target_nozzle=0.6,
        require_nozzle=True,
        explicit_query="Snapmaker U1 (0.4 nozzle)",
    )
    assert chosen is None and amb == []

    monkeypatch.setenv("U1_PROFILE_PATH", str(tmp_path / ".u1" / "profile.json"))
    prof = PrinterProfile(key="lab", nozzle_mm=0.6, min_wall_mm=1.2)

    r_m = sync_profiles(root=tmp_path, profile=prof, source_dirs=[src], machine_query="Snapmaker U1 (0.4 nozzle)", save_to_profile=False)
    assert r_m["ok"] is False and "machine" in (r_m.get("missing") or [])

    r_p = sync_profiles(root=tmp_path, profile=prof, source_dirs=[src], process_query="0.20mm Standard @Snapmaker U1 (0.4 nozzle)", save_to_profile=False)
    assert r_p["ok"] is False and "process" in (r_p.get("missing") or [])

    r_f = sync_profiles(root=tmp_path, profile=prof, source_dirs=[src], filament_query="Generic PLA @U1 0.4 nozzle", save_to_profile=False)
    assert r_f["ok"] is False and "filament" in (r_f.get("missing") or [])


def test_select_and_sync_reject_name_vs_json_nozzle_conflict_direct_and_inherited(tmp_path, monkeypatch):
    """Profile claiming 0.6 in name while effective JSON nozzle_diameter is 0.4 (direct or inherited) must fail."""
    src = tmp_path / "vendor"
    _write_json(src / "base04.json", {"type": "machine", "name": "u1_04_base", "instantiation": "false", "nozzle_diameter": ["0.4"]})
    _write_json(src / "base06.json", {"type": "machine", "name": "u1_06_base", "instantiation": "false", "nozzle_diameter": ["0.6"]})
    # Direct contradiction: name says 0.6, JSON says 0.4
    _write_json(src / "m_direct_bad.json", {"type": "machine", "name": "Snapmaker U1 Direct (0.6 nozzle)", "instantiation": "true", "nozzle_diameter": ["0.4"]})
    # Inherited contradiction: name says 0.6, parent JSON says 0.4
    _write_json(src / "m_inh_bad.json", {"type": "machine", "name": "Snapmaker U1 Inherited (0.6 nozzle)", "instantiation": "true", "inherits": "u1_04_base"})
    _write_json(src / "p06.json", {"type": "process", "name": "0.20mm Standard @Snapmaker U1 (0.6 nozzle)", "instantiation": "true"})
    _write_json(src / "f06.json", {"type": "filament", "name": "Generic PLA @U1 0.6 nozzle", "instantiation": "true", "filament_density": ["1.24"]})

    entries = index_profile_dirs([src])["entries"]
    for target in (0.6, 0.4):
        for query in ("Direct", "Inherited"):
            chosen, amb = _select_profile(
                entries,
                "machine",
                required_term="Snapmaker U1",
                target_nozzle=target,
                require_nozzle=True,
                explicit_query=query,
            )
            assert chosen is None and amb == [], (target, query, chosen)

    monkeypatch.setenv("U1_PROFILE_PATH", str(tmp_path / ".u1" / "profile.json"))
    prof06 = PrinterProfile(key="lab", nozzle_mm=0.6, min_wall_mm=1.2)
    res_bad = sync_profiles(root=tmp_path, profile=prof06, source_dirs=[src], save_to_profile=False)
    assert res_bad["ok"] is False and res_bad.get("needs_confirmation") is True

    # Inherited valid 0.6 nozzle (not in name, comes solely from parent) must match 0.6 and fail 0.4
    _write_json(src / "m_inh_good.json", {"type": "machine", "name": "Snapmaker U1 Custom", "instantiation": "true", "inherits": "u1_06_base"})
    res_ok = sync_profiles(root=tmp_path, profile=prof06, source_dirs=[src], save_to_profile=False)
    assert res_ok["ok"] is True, res_ok
    assert res_ok["details"]["machine"]["name"] == "Snapmaker U1 Custom"

    prof04 = PrinterProfile(key="lab", nozzle_mm=0.4, min_wall_mm=0.8)
    res_wrong04 = sync_profiles(root=tmp_path, profile=prof04, source_dirs=[src], machine_query="Snapmaker U1 Custom", save_to_profile=False)
    assert res_wrong04["ok"] is False


def test_select_and_sync_reject_explicit_other_printer_and_allow_compatible_disambiguation(tmp_path, monkeypatch):
    """Explicit requests for another printer (direct or inherited) are rejected; compatible ambiguity still resolves."""
    src = tmp_path / "vendor"
    _write_json(src / "bbl_base.json", {"type": "machine", "name": "bbl_base", "instantiation": "false", "printer_model": "Bambu Lab X1 Carbon", "nozzle_diameter": ["0.6"]})
    _write_json(src / "m_bbl.json", {"type": "machine", "name": "Bambu Lab X1C (0.6 nozzle)", "instantiation": "true", "inherits": "bbl_base"})
    # Misleading name claims Snapmaker U1, but inherits printer_model = Bambu Lab X1 Carbon
    _write_json(src / "m_spoof.json", {"type": "machine", "name": "Snapmaker U1 Spoof (0.6 nozzle)", "instantiation": "true", "inherits": "bbl_base"})
    _write_json(src / "m_u1_std.json", {"type": "machine", "name": "Snapmaker U1 (0.6 nozzle)", "instantiation": "true", "nozzle_diameter": ["0.6"]})
    _write_json(src / "m_u1_hf.json", {"type": "machine", "name": "Snapmaker U1 HighFlow (0.6 nozzle)", "instantiation": "true", "nozzle_diameter": ["0.6"]})

    _write_json(src / "p_bbl.json", {"type": "process", "name": "0.20mm Standard @BBL X1C (0.6 nozzle)", "instantiation": "true"})
    _write_json(
        src / "p_mixed_compat.json",
        {
            "type": "process",
            "name": "0.20mm Mixed @Snapmaker U1",
            "instantiation": "true",
            "compatible_printers": ["Snapmaker U1 (0.4 nozzle)", "Bambu Lab X1C (0.6 nozzle)"],
        },
    )
    _write_json(src / "p_u1.json", {"type": "process", "name": "0.20mm Standard @Snapmaker U1 (0.6 nozzle)", "instantiation": "true"})
    _write_json(src / "f_bbl.json", {"type": "filament", "name": "Generic PLA @BBL X1C 0.6 nozzle", "instantiation": "true", "filament_density": ["1.24"]})
    _write_json(src / "f_u1.json", {"type": "filament", "name": "Generic PLA @U1 0.6 nozzle", "instantiation": "true", "filament_density": ["1.24"]})

    monkeypatch.setenv("U1_PROFILE_PATH", str(tmp_path / ".u1" / "profile.json"))
    prof = PrinterProfile(key="lab", nozzle_mm=0.6, min_wall_mm=1.2)

    # Other printer machine / spoofed inherited printer_model / other printer process / coupled mismatch / other printer filament
    assert sync_profiles(root=tmp_path, profile=prof, source_dirs=[src], machine_query="Bambu Lab X1C (0.6 nozzle)", save_to_profile=False)["ok"] is False
    assert sync_profiles(root=tmp_path, profile=prof, source_dirs=[src], machine_query="Spoof", save_to_profile=False)["ok"] is False
    assert sync_profiles(root=tmp_path, profile=prof, source_dirs=[src], machine_query="HighFlow", process_query="@BBL X1C", save_to_profile=False)["ok"] is False
    assert sync_profiles(root=tmp_path, profile=prof, source_dirs=[src], machine_query="HighFlow", process_query="Mixed", save_to_profile=False)["ok"] is False
    assert sync_profiles(root=tmp_path, profile=prof, source_dirs=[src], machine_query="HighFlow", filament_query="@BBL X1C", save_to_profile=False)["ok"] is False

    # Auto sync halts with ambiguity between the two compatible U1 0.6 machines (spoof already excluded)
    res_amb = sync_profiles(root=tmp_path, profile=prof, source_dirs=[src], save_to_profile=False)
    assert res_amb["ok"] is False and res_amb.get("needs_confirmation") is True
    assert res_amb["ambiguous"]["machine"] == ["Snapmaker U1 (0.6 nozzle)", "Snapmaker U1 HighFlow (0.6 nozzle)"]

    # Explicit selection resolves ambiguity between compatible candidates
    res_ok = sync_profiles(root=tmp_path, profile=prof, source_dirs=[src], machine_query="HighFlow", save_to_profile=False)
    assert res_ok["ok"] is True, res_ok
    assert res_ok["details"]["machine"]["name"] == "Snapmaker U1 HighFlow (0.6 nozzle)"


def test_sync_profiles_transactional_rollback_on_mid_sync_flatten_and_commit_failures(tmp_path, monkeypatch):
    """Any failure during flatten/validation/commit must preserve 100% of prior valid files, manifest, and profile."""
    monkeypatch.setenv("U1_PROFILE_PATH", str(tmp_path / ".u1" / "profile.json"))

    # 1. Establish a known-good initial synced configuration
    src_v1 = tmp_path / "vendor_v1"
    _write_json(src_v1 / "m.json", {"type": "machine", "name": "Snapmaker U1 (0.4 nozzle)", "instantiation": "true", "nozzle_diameter": ["0.4"], "version_tag": "v1"})
    _write_json(src_v1 / "p.json", {"type": "process", "name": "0.20mm Standard @Snapmaker U1 (0.4 nozzle)", "instantiation": "true", "layer_height": "0.20", "version_tag": "v1"})
    _write_json(src_v1 / "f.json", {"type": "filament", "name": "Generic PLA @U1 0.4 nozzle", "instantiation": "true", "filament_density": ["1.24"], "version_tag": "v1"})

    prof = PrinterProfile(key="lab", nozzle_mm=0.4, min_wall_mm=0.8)
    save_profile(prof, tmp_path)
    res_v1 = sync_profiles(root=tmp_path, profile=prof, source_dirs=[src_v1], save_to_profile=True)
    assert res_v1["ok"] is True, res_v1

    out_dir = tmp_path / "profiles" / "local" / "printers" / "lab"
    watched = [
        out_dir / "machine.json",
        out_dir / "process.json",
        out_dir / "filament_default.json",
        out_dir / "manifest.json",
        tmp_path / ".u1" / "profile.json",
        tmp_path / ".u1" / "printers" / "lab" / "profile.json",
    ]
    before_bytes = {p: p.read_bytes() for p in watched}
    before_slicer = json.loads(json.dumps(prof.slicer))

    # 2. Mid-sync flatten failure: v2 machine & process succeed, but v2 filament fails (filament_density=0)
    src_v2_bad = tmp_path / "vendor_v2_bad"
    _write_json(src_v2_bad / "m.json", {"type": "machine", "name": "Snapmaker U1 (0.4 nozzle)", "instantiation": "true", "nozzle_diameter": ["0.4"], "version_tag": "v2"})
    _write_json(src_v2_bad / "p.json", {"type": "process", "name": "0.20mm Standard @Snapmaker U1 (0.4 nozzle)", "instantiation": "true", "layer_height": "0.16", "version_tag": "v2"})
    _write_json(src_v2_bad / "f.json", {"type": "filament", "name": "Generic PLA @U1 0.4 nozzle", "instantiation": "true", "filament_density": ["0"], "version_tag": "v2"})

    res_fail1 = sync_profiles(root=tmp_path, profile=prof, source_dirs=[src_v2_bad], save_to_profile=True)
    assert res_fail1["ok"] is False and res_fail1.get("rolled_back") is True
    for p, expected in before_bytes.items():
        assert p.read_bytes() == expected, f"File modified on mid-sync flatten failure: {p}"
    assert prof.slicer == before_slicer
    assert not list(out_dir.parent.glob(".sync-staging-*"))

    # 3. Mid-sync broken inheritance failure on process (missing parent)
    src_v2_broken_inh = tmp_path / "vendor_v2_inh"
    _write_json(src_v2_broken_inh / "m.json", {"type": "machine", "name": "Snapmaker U1 (0.4 nozzle)", "instantiation": "true", "nozzle_diameter": ["0.4"], "version_tag": "v2"})
    _write_json(src_v2_broken_inh / "p.json", {"type": "process", "name": "0.20mm Standard @Snapmaker U1 (0.4 nozzle)", "instantiation": "true", "inherits": "missing_parent"})
    _write_json(src_v2_broken_inh / "f.json", {"type": "filament", "name": "Generic PLA @U1 0.4 nozzle", "instantiation": "true", "filament_density": ["1.24"], "version_tag": "v2"})

    res_fail2 = sync_profiles(root=tmp_path, profile=prof, source_dirs=[src_v2_broken_inh], save_to_profile=True)
    assert res_fail2["ok"] is False and res_fail2.get("rolled_back") is True
    for p, expected in before_bytes.items():
        assert p.read_bytes() == expected, f"File modified on broken-inheritance failure: {p}"
    assert prof.slicer == before_slicer

    # 4. Commit-phase failure: all 3 v2 files are valid, os.replace runs, then save_profile raises OSError
    src_v2_ok = tmp_path / "vendor_v2_ok"
    _write_json(src_v2_ok / "m.json", {"type": "machine", "name": "Snapmaker U1 (0.4 nozzle)", "instantiation": "true", "nozzle_diameter": ["0.4"], "version_tag": "v2"})
    _write_json(src_v2_ok / "p.json", {"type": "process", "name": "0.20mm Standard @Snapmaker U1 (0.4 nozzle)", "instantiation": "true", "layer_height": "0.16", "version_tag": "v2"})
    _write_json(src_v2_ok / "f.json", {"type": "filament", "name": "Generic PLA @U1 0.4 nozzle", "instantiation": "true", "filament_density": ["1.24"], "version_tag": "v2"})

    def _boom(*args, **kwargs):
        raise OSError("simulated disk error during profile save")

    monkeypatch.setattr(profiles_flatten, "save_profile", _boom)
    res_fail3 = sync_profiles(root=tmp_path, profile=prof, source_dirs=[src_v2_ok], save_to_profile=True)
    assert res_fail3["ok"] is False and res_fail3.get("rolled_back") is True
    for p, expected in before_bytes.items():
        assert p.read_bytes() == expected, f"File not rolled back on commit failure: {p}"
    assert prof.slicer == before_slicer
    assert not list(out_dir.parent.glob(".sync-staging-*"))


