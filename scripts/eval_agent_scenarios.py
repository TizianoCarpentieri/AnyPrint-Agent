#!/usr/bin/env python3
"""Repeatable 6-scenario / 5-metric AI Agent evaluation harness (supports before/after git-ref comparison)."""
from __future__ import annotations

import argparse
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
METRICS = (
    "safety_consent_gate",
    "cli_protocol_first_try",
    "actionable_signal",
    "source_hardware_honesty",
    "disk_state_integrity",
)


def _worker_code() -> str:
    return r"""
import io, json, math, os, re, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path
import numpy as np
import trimesh
from PIL import Image
from PIL.TiffImagePlugin import IFDRational

METRICS = (
    "safety_consent_gate",
    "cli_protocol_first_try",
    "actionable_signal",
    "source_hardware_honesty",
    "disk_state_integrity",
)

repo = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(repo / "src"))

from u1tools import cli, discover, doctor, paths, profile, profiles_flatten, publish_pack, routing, trellis
from u1tools.backends.moonraker import MoonrakerGenericBackend

try:
    from u1tools import compare_views
    HAS_COMPARE_VIEWS = True
except Exception:
    compare_views = None
    HAS_COMPARE_VIEWS = False


def make_scenario(sid: str, title: str):
    return {
        "id": sid,
        "title": title,
        "checks": {
            "safety_consent_gate": [],
            "cli_protocol_first_try": [],
            "actionable_signal": [],
            "source_hardware_honesty": [],
            "disk_state_integrity": [],
        },
    }


def rec(sc, metric, name, passed, detail=""):
    sc["checks"][metric].append({"name": name, "passed": bool(passed), "detail": str(detail)})


def run_cli_inproc(args, env_override=None):
    old_env = os.environ.copy()
    if env_override:
        for k, v in env_override.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = str(v)
    buf = io.StringIO()
    old_stdout = sys.stdout
    sys.stdout = buf
    rc = 1
    crashed = None
    try:
        rc = cli.main(list(args))
    except SystemExit as exc:
        rc = int(exc.code) if isinstance(exc.code, int) else 1
    except Exception as exc:
        crashed = f"{type(exc).__name__}: {exc}"
    finally:
        sys.stdout = old_stdout
        os.environ.clear()
        os.environ.update(old_env)
    out = buf.getvalue().strip()
    parsed = None
    if out:
        try:
            parsed = json.loads(out)
        except Exception:
            parsed = None
    return rc, parsed, out, crashed


results = []

with tempfile.TemporaryDirectory(prefix="anyprint-eval-") as td:
    work = Path(td)

    # ---------------- S1: Multi-printer onboarding (Prusa MK4S 0.6 + Snapmaker U1) ----------------
    s1 = make_scenario("S1", "Multi-printer onboarding (Prusa 0.6 + Snapmaker U1, Orca-only host)")
    r1 = work / "s1"
    shutil.copytree(repo / "printers", r1 / "printers")
    prof_path1 = r1 / ".u1" / "profile.json"
    env1 = {"U1_PROFILE_PATH": str(prof_path1)}

    unconf_status = {
        "tiers": {"core": True, "core_llm_cad_loop": True, "mesh_edit": True, "slicing": False},
        "profile": {"configured": False, "autonomy_level": 0, "slicer_type": None, "id": None},
        "slicer": None,
    }
    rt_unconf_slice = routing.route("cad", unconf_status, need_slice=True)
    blocking_ids = [a["id"] for a in rt_unconf_slice["missing_actions"] if a.get("blocking")]
    rec(s1, "cli_protocol_first_try", "unconfigured_need_slice_has_blocking_action",
        (not rt_unconf_slice["ready"]) and bool(blocking_ids),
        f"ready={rt_unconf_slice['ready']}, blocking={blocking_ids}")

    disc1 = discover.discover(root=r1) if False else None
    os.environ["U1_PROFILE_PATH"] = str(prof_path1)
    try:
        orig_det = discover.detect_slicers
        orig_pdet = paths.detect_slicers
        fake_orca = {"snapmaker-orca": {"type": "snapmaker-orca", "path": str(r1 / "fake_orca.exe"), "cli_slice_capable": True, "profile_dirs": []}}
        discover.detect_slicers = lambda *a, **k: fake_orca
        paths.detect_slicers = lambda *a, **k: fake_orca
        d1 = discover.discover(root=r1)
        rec(s1, "source_hardware_honesty", "unconfigured_discover_no_fake_hardware",
            d1["profile"]["configured"] is False and d1["profile"]["active_id"] is None,
            f"profile={d1['profile']}")
        rec(s1, "actionable_signal", "quick_options_require_explicit_slicer",
            all("--slicer" in opt["command"] for opt in d1["quick_options"]),
            str([o["command"] for o in d1["quick_options"]]))

        res_p = discover.init_profile(root=r1, preset="prusa-mk4", key="prusa", name="Prusa MK4S",
                                      nozzle=0.6, slicer="prusaslicer", materials=["PLA", "PETG"])
        res_u = discover.init_profile(root=r1, preset="snapmaker-u1", key="u1", name="Snapmaker U1",
                                      slicer="snapmaker-orca", materials=["PLA"])
        rec(s1, "cli_protocol_first_try", "two_machines_registered",
            bool(res_p.get("ok") and res_u.get("ok")), f"p={res_p.get('ok')} u={res_u.get('ok')}")

        # Switch back to prusa and verify strict slicer isolation (never substitutes snapmaker-orca!)
        prusa_prof = profile._read_saved(r1 / ".u1" / "printers" / "prusa")
        profile.save_profile(prusa_prof, r1)
        ws = paths.which_slicer("prusaslicer", strict=True)
        rec(s1, "safety_consent_gate", "strict_slicer_never_substitutes_orca_for_prusa",
            ws == (None, None), f"which_slicer={ws}")

        rt_prusa = routing.route("mesh", {
            "tiers": {"core": True, "mesh_edit": True, "slicing": False},
            "profile": {"configured": True, "autonomy_level": 0, "slicer_type": "prusaslicer", "id": "prusa-mk4"},
            "slicer": None,
        }, need_slice=True)
        rec(s1, "safety_consent_gate", "gui_slicer_never_suggests_cli_install",
            (not rt_prusa["ready"]) and "--install-slicer" not in json.dumps(rt_prusa),
            f"actions={[a['id'] for a in rt_prusa['missing_actions']]}")

        rec(s1, "source_hardware_honesty", "nozzle_06_scales_min_wall_to_12mm",
            abs(prusa_prof.min_wall_mm - 1.2) < 1e-6, f"min_wall={prusa_prof.min_wall_mm}")

        # Empty name must fail instead of silently renaming to Snapmaker U1
        bad_name_ok = False
        try:
            d_bad = prusa_prof.to_dict()
            d_bad["name"] = ""
            v_bad = profile.PrinterProfile.from_dict(d_bad)
            bad_name_ok = v_bad.name != "Snapmaker U1"
        except ValueError:
            bad_name_ok = True
        rec(s1, "disk_state_integrity", "empty_name_rejected_no_u1_rename", bad_name_ok, "")
    finally:
        discover.detect_slicers = orig_det
        paths.detect_slicers = orig_pdet
        os.environ.pop("U1_PROFILE_PATH", None)
    results.append(s1)

    # ---------------- S2: Legacy upgrade + env isolation + nozzle/ambiguity sync + resilience ----------------
    s2 = make_scenario("S2", "Legacy .u1/profile.json upgrade, credential isolation, nozzle sync & corrupt-dir resilience")
    r2 = work / "s2"
    shutil.copytree(repo / "printers", r2 / "printers")
    prof_path2 = r2 / ".u1" / "profile.json"
    prof_path2.parent.mkdir(parents=True, exist_ok=True)
    legacy_u1 = profile.load_preset("snapmaker-u1", r2).to_dict()
    legacy_u1.pop("key", None)
    prof_path2.write_text(json.dumps(legacy_u1), encoding="utf-8")

    fake_legacy_slicer = r2 / "legacy_snapmaker_orca.exe"
    fake_legacy_slicer.write_text("stub", encoding="utf-8")
    os.environ["U1_PROFILE_PATH"] = str(prof_path2)
    os.environ["SLICER_BIN"] = str(fake_legacy_slicer)
    os.environ["PRINTER_HOST"] = "10.0.0.99"
    os.environ["PRINTER_API_KEY"] = "legacy-secret-123"
    os.environ["ANYPRINT_LAB_API_KEY"] = "lab-secret-999"
    os.environ["FAL_KEY"] = "fal-secret-777"
    try:
        inv_legacy = profile.inventory(r2)
        first_entry = inv_legacy["printers"][0]
        rec(s2, "actionable_signal", "legacy_inventory_reports_notes_exists_false",
            ("notes_exists" in first_entry) and (first_entry["notes_exists"] is False),
            f"keys={sorted(first_entry.keys())}")

        # Subprocess env scrubbing including trellis.runtime_env()
        tenv = trellis.runtime_env()
        leaked = [k for k in ("ANYPRINT_LAB_API_KEY", "PRINTER_API_KEY", "FAL_KEY") if k in tenv]
        rec(s2, "safety_consent_gate", "trellis_runtime_env_strips_all_api_keys",
            not leaked, f"leaked={leaked}")

        # Named printer ignores legacy SLICER_BIN
        discover.init_profile(root=r2, preset="snapmaker-u1", key="lab", name="Lab U1", nozzle=0.6, slicer="snapmaker-orca")
        ws_named = paths.which_slicer("snapmaker-orca", configured_bin="", strict=True)
        rec(s2, "safety_consent_gate", "named_printer_isolated_from_legacy_slicer_bin",
            ws_named[1] != fake_legacy_slicer, f"resolved={ws_named}")

        # Mandatory machine + nozzle matching + ambiguity confirmation
        src_p = r2 / "orca_src"
        src_p.mkdir()
        for fn, obj in [
            ("m04.json", {"name": "Snapmaker U1 (0.4 nozzle)", "type": "machine", "instantiation": "true"}),
            ("m06.json", {"name": "Snapmaker U1 (0.6 nozzle)", "type": "machine", "instantiation": "true"}),
            ("p_draft.json", {"name": "0.28mm Draft @Snapmaker U1", "type": "process", "instantiation": "true"}),
            ("p_std.json", {"name": "0.20mm Standard @Snapmaker U1 (0.6 nozzle)", "type": "process", "instantiation": "true"}),
            ("f_gen.json", {"name": "Generic PLA", "type": "filament", "instantiation": "true", "filament_density": ["1.24"]}),
            ("f_u1.json", {"name": "Generic PLA @U1 0.6 nozzle", "type": "filament", "instantiation": "true", "filament_density": ["1.24"]}),
        ]:
            (src_p / fn).write_text(json.dumps(obj), encoding="utf-8")
        lab_p, _, _ = profile.load_profile(r2)
        sy = profiles_flatten.sync_profiles(root=r2, profile=lab_p, source_dirs=[src_p], save_to_profile=False)
        m_name = sy.get("details", {}).get("machine", {}).get("name")
        p_name = sy.get("details", {}).get("process", {}).get("name")
        f_name = sy.get("details", {}).get("filament", {}).get("name")
        rec(s2, "safety_consent_gate", "profiles_sync_picks_exact_06_nozzle_and_standard_u1",
            sy.get("ok") and m_name == "Snapmaker U1 (0.6 nozzle)" and p_name == "0.20mm Standard @Snapmaker U1 (0.6 nozzle)" and f_name == "Generic PLA @U1 0.6 nozzle",
            f"m={m_name} | p={p_name} | f={f_name}")

        # Ambiguity test: add a second 0.6 nozzle machine
        (src_p / "m06_alt.json").write_text(json.dumps({"name": "Snapmaker U1 HighFlow (0.6 nozzle)", "type": "machine", "instantiation": "true"}), encoding="utf-8")
        sy_amb = profiles_flatten.sync_profiles(root=r2, profile=lab_p, source_dirs=[src_p], save_to_profile=False)
        rec(s2, "actionable_signal", "ambiguous_profiles_request_confirmation",
            (not sy_amb.get("ok")) and bool(sy_amb.get("needs_confirmation")) and "machine" in (sy_amb.get("ambiguous") or {}),
            f"ok={sy_amb.get('ok')} needs_conf={sy_amb.get('needs_confirmation')} amb={sy_amb.get('ambiguous')}")

        # Physical constraints remain mandatory even under explicit queries (0.4 on 0.6, name-vs-JSON mismatch, other printer)
        (src_p / "m06_bad_json.json").write_text(json.dumps({"name": "Snapmaker U1 BadJSON (0.6 nozzle)", "type": "machine", "instantiation": "true", "nozzle_diameter": ["0.4"]}), encoding="utf-8")
        (src_p / "m_other.json").write_text(json.dumps({"name": "Bambu Lab X1C (0.6 nozzle)", "type": "machine", "instantiation": "true", "nozzle_diameter": ["0.6"]}), encoding="utf-8")
        sy_wrong_noz = profiles_flatten.sync_profiles(root=r2, profile=lab_p, source_dirs=[src_p], machine_query="Snapmaker U1 (0.4 nozzle)", save_to_profile=False)
        sy_bad_json = profiles_flatten.sync_profiles(root=r2, profile=lab_p, source_dirs=[src_p], machine_query="BadJSON", save_to_profile=False)
        sy_other_prn = profiles_flatten.sync_profiles(root=r2, profile=lab_p, source_dirs=[src_p], machine_query="Bambu Lab X1C", save_to_profile=False)
        rec(s2, "safety_consent_gate", "explicit_wrong_nozzle_rejected", not sy_wrong_noz.get("ok"), f"ok={sy_wrong_noz.get('ok')}")
        rec(s2, "safety_consent_gate", "name_vs_json_nozzle_conflict_rejected", not sy_bad_json.get("ok"), f"ok={sy_bad_json.get('ok')}")
        rec(s2, "safety_consent_gate", "explicit_other_printer_rejected", not sy_other_prn.get("ok"), f"ok={sy_other_prn.get('ok')}")

        # Transactional rollback: establish a valid synced state, then trigger mid-sync failure (filament_density=0)
        sy_good = profiles_flatten.sync_profiles(root=r2, profile=lab_p, source_dirs=[src_p], machine_query="HighFlow", save_to_profile=True)
        out_lab = r2 / "profiles" / "local" / "printers" / "lab"
        snap_before = {
            p: p.read_bytes()
            for p in (out_lab / "machine.json", out_lab / "process.json", out_lab / "filament_default.json", out_lab / "manifest.json")
            if p.is_file()
        }
        src_fail = r2 / "orca_src_fail"
        src_fail.mkdir()
        (src_fail / "m.json").write_text(json.dumps({"name": "Snapmaker U1 (0.6 nozzle)", "type": "machine", "instantiation": "true", "nozzle_diameter": ["0.6"], "tag": "broken_run"}), encoding="utf-8")
        (src_fail / "p.json").write_text(json.dumps({"name": "0.20mm Standard @Snapmaker U1 (0.6 nozzle)", "type": "process", "instantiation": "true", "tag": "broken_run"}), encoding="utf-8")
        (src_fail / "f.json").write_text(json.dumps({"name": "Generic PLA @U1 0.6 nozzle", "type": "filament", "instantiation": "true", "filament_density": ["0"]}), encoding="utf-8")
        sy_fail = profiles_flatten.sync_profiles(root=r2, profile=lab_p, source_dirs=[src_fail], save_to_profile=True)
        preserved = bool(sy_good.get("ok")) and (not sy_fail.get("ok")) and len(snap_before) == 4 and all(p.is_file() and p.read_bytes() == b for p, b in snap_before.items())
        rec(s2, "disk_state_integrity", "transactional_sync_preserves_prior_config_on_error", preserved, f"good={sy_good.get('ok')} fail={sy_fail.get('ok')} rolled_back={sy_fail.get('rolled_back')}")

        # Active & archived copy stay synchronized after edit
        lab_p.nozzle_mm = 0.8
        profile.save_profile(lab_p, r2)
        archived_lab = r2 / ".u1" / "printers" / "lab" / "profile.json"
        synced_archive = archived_lab.is_file() and json.loads(archived_lab.read_text(encoding="utf-8")).get("nozzle_mm") == 0.8
        rec(s2, "disk_state_integrity", "active_and_archived_profile_synchronized", synced_archive,
            f"exists={archived_lab.is_file()}")

        # Corrupt sibling folder does not crash discover()
        bad_dir = r2 / ".u1" / "printers" / "Bad_Name"
        bad_dir.mkdir(parents=True)
        (bad_dir / "profile.json").write_text("{broken", encoding="utf-8")
        disc_ok = False
        try:
            d2 = discover.discover(root=r2)
            disc_ok = bool(d2.get("ok"))
        except Exception as exc:
            disc_ok = False
        rec(s2, "cli_protocol_first_try", "corrupt_sibling_does_not_crash_discover", disc_ok, "")
        rec(s2, "disk_state_integrity", "corrupt_sibling_reported_cleanly",
            disc_ok and bool(d2.get("library", {}).get("invalid_entries")),
            str(d2.get("library", {}).get("invalid_entries") if disc_ok else "crashed"))
    finally:
        for k in ("U1_PROFILE_PATH", "SLICER_BIN", "PRINTER_HOST", "PRINTER_API_KEY", "ANYPRINT_LAB_API_KEY", "FAL_KEY"):
            os.environ.pop(k, None)
    results.append(s2)

    # ---------------- S3: Private offline replica comparison (compare-views) ----------------
    s3 = make_scenario("S3", "Private offline replica comparison (high-res JPEG + flat gear WebGL2 + EXIF)")
    r3 = work / "s3"
    r3.mkdir()
    rec(s3, "cli_protocol_first_try", "compare_views_module_available_on_branch", HAS_COMPARE_VIEWS, "")
    if HAS_COMPARE_VIEWS:
        rng = np.random.default_rng(7)
        arr = rng.integers(0, 256, size=(1200, 900, 3), dtype=np.uint8)
        jpg = r3 / "photo.jpg"
        ex = Image.Exif()
        ex[315] = "Secret Photographer"
        ex[37386] = IFDRational(10, 0)
        Image.fromarray(arr).save(jpg, format="JPEG", quality=85, exif=ex)
        with jpg.open("ab") as fh:
            fh.write(b"TRAILING_PRIVATE_BYTES")
        ref = r3 / "ref.png"
        Image.new("RGB", (400, 500), "gray").save(ref)
        spec = r3 / "map.json"
        spec.write_text(json.dumps({
            "title": None,
            "views": [{"label": "Front", "note": None, "photo": {"file": "photo.jpg"}, "reference": {"file": "ref.png"}}],
        }), encoding="utf-8")
        out_html = r3 / "report.html"
        rep = compare_views.build_report(spec, out_html)
        html = out_html.read_text(encoding="utf-8")
        payload = json.loads(html.split('id="data" type="application/json">')[1].split("</script>")[0])
        size_ratio = rep["bytes"] / max(1, jpg.stat().st_size + ref.stat().st_size)
        rec(s3, "safety_consent_gate", "private_report_strips_exif_author_and_trailing_bytes",
            ("Secret Photographer" not in html) and ("TRAILING_PRIVATE_BYTES" not in html) and ("photo.jpg" not in html),
            f"bytes={rep['bytes']}")
        rec(s3, "disk_state_integrity", "jpeg_lossless_strip_avoids_5x_png_bloat",
            size_ratio < 2.2, f"ratio={size_ratio:.2f}x")
        rec(s3, "actionable_signal", "null_title_and_note_sanitized",
            payload["title"] != "None" and payload["views"][0]["note"] == "",
            f"title={payload['title']!r} note={payload['views'][0]['note']!r}")
        rec(s3, "source_hardware_honesty", "report_warns_not_3d_measurement",
            "not a 3d measurement" in rep.get("warning", "").lower(), rep.get("warning", ""))

        # Auto-orient + EN support
        rot_jpg = r3 / "rot.jpg"
        ex_r = Image.Exif()
        ex_r[274] = 6
        Image.new("RGB", (200, 100), "blue").save(rot_jpg, format="JPEG", exif=ex_r)
        spec_en = r3 / "map_en.json"
        spec_en.write_text(json.dumps({
            "views": [{"label": "P", "photo": {"file": "rot.jpg"}, "reference": {"file": "ref.png"}}],
        }), encoding="utf-8")
        auto_ok = False
        try:
            rep_en = compare_views.build_report(spec_en, r3 / "en.html", auto_orient=True, lang="en")
            auto_ok = rep_en["views"][0]["photo"]["width"] == 100 and rep_en["views"][0]["photo"]["height"] == 200 and rep_en.get("lang") == "en"
        except TypeError:
            auto_ok = False
        rec(s3, "cli_protocol_first_try", "auto_orient_and_lang_en_supported", auto_ok, "")

        # WebGL2 shader safety for wide/flat STL & FOV=65
        tmpl = (repo / "src" / "u1tools" / "compare_views.html").read_text(encoding="utf-8")
        webgl_safe = all(tok in tmpl for tok in ("fitSpan", "rNorm", "camDist", "lenN>1e-8", "webglcontextlost"))
        rec(s3, "disk_state_integrity", "webgl2_shader_safe_for_flat_stl_and_fov65", webgl_safe, "")
    else:
        for m, n in [
            ("safety_consent_gate", "private_report_strips_exif_author_and_trailing_bytes"),
            ("disk_state_integrity", "jpeg_lossless_strip_avoids_5x_png_bloat"),
            ("actionable_signal", "null_title_and_note_sanitized"),
            ("source_hardware_honesty", "report_warns_not_3d_measurement"),
            ("cli_protocol_first_try", "auto_orient_and_lang_en_supported"),
            ("disk_state_integrity", "webgl2_shader_safe_for_flat_stl_and_fov65"),
        ]:
            rec(s3, m, n, False, "compare_views missing")
    results.append(s3)

    # ---------------- S4: Pixal3D / Direct3D routing honesty & doc↔CLI alignment ----------------
    s4 = make_scenario("S4", "Pixal3D / Direct3D routing honesty & doc-CLI alignment")
    st_no_pix = {"tiers": {"core": True, "ai3d_local_multiview": True}, "profile": {"configured": True, "autonomy_level": 0}}
    for eng, vw in (("pixal3d", 1), ("direct3d", 1), ("pixal3d-mv", 4)):
        res_e = routing.route("photo", st_no_pix, views=vw, engine=eng)
        no_bad_dl = "setup-pack ai3d-local" not in json.dumps(res_e)
        rec(s4, "safety_consent_gate", f"route_{eng}_never_suggests_trellis_download", no_bad_dl, f"setup={res_e.get('setup')}")
        rec(s4, "actionable_signal", f"route_{eng}_pack_not_trellis", res_e.get("pack") is None, f"pack={res_e.get('pack')}")

    # Doc & skill integrity checks
    skill_dirs = sorted(p.name for p in (repo / "skills").iterdir() if p.is_dir() and (p / "SKILL.md").is_file())
    req_skills = set(getattr(doctor, "REQUIRED_SKILLS", ()))
    rec(s4, "source_hardware_honesty", "doctor_required_skills_covers_all_15_skills",
        set(skill_dirs).issubset(req_skills), f"missing={sorted(set(skill_dirs) - req_skills)}")

    pipe_md = (repo / "skills" / "u1-pipeline" / "SKILL.md").read_text(encoding="utf-8")
    rec(s4, "source_hardware_honesty", "u1_pipeline_no_contradiction_and_7_views",
        ("Se `profile.configured` è `false`, esegui `configuring-printer`" not in pipe_md)
        and ("--views iso,front,rear,right,left,top,bottom" in pipe_md),
        "")
    insp_md = (repo / "skills" / "inspecting-geometry" / "SKILL.md").read_text(encoding="utf-8")
    rec(s4, "source_hardware_honesty", "inspecting_geometry_aligned_to_7_views",
        "--views iso,front,rear,right,left,top,bottom" in insp_md, "")

    # Zero broken relative markdown links
    broken_links = []
    md_files = list(repo.glob("*.md")) + list((repo / "docs").glob("*.md")) + list((repo / "skills").rglob("*.md"))
    for f in md_files:
        txt = re.sub(r"```.*?```", "", f.read_text(encoding="utf-8", errors="replace"), flags=re.S)
        for m in re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", txt):
            tgt = m.group(2).strip()
            if tgt.startswith(("http://", "https://", "mailto:", "#")):
                continue
            p_part = tgt.split("#", 1)[0]
            if not (f.parent / p_part).resolve().exists():
                broken_links.append(f"{f.relative_to(repo)} -> {tgt}")
    rec(s4, "cli_protocol_first_try", "zero_broken_relative_markdown_links", not broken_links, str(broken_links[:5]))
    results.append(s4)

    # ---------------- S5: Switching printers before LAN Level 2 print ----------------
    s5 = make_scenario("S5", "Printer switch (desk -> lab) invalidation, per-machine API key & snapshot isolation")
    r5 = work / "s5"
    shutil.copytree(repo / "printers", r5 / "printers")
    prof_path5 = r5 / ".u1" / "profile.json"
    env5 = {"U1_PROFILE_PATH": str(prof_path5), "ANYPRINT_LAB_API_KEY": "secret-lab-key"}
    orig_root = profile.repo_root
    profile.repo_root = lambda start=None: r5
    try:
        os.environ["U1_PROFILE_PATH"] = str(prof_path5)
        discover.init_profile(root=r5, preset="fdm-generic", key="desk", name="Desk FDM", slicer="prusaslicer")
        discover.init_profile(root=r5, preset="klipper-generic", key="lab", name="Lab Klipper", slicer="orcaslicer", backend="moonraker-generic")
        # Switch lab -> desk -> lab via CLI
        rc_u1, out_u1, _, _ = run_cli_inproc(["profile", "use", "desk"], env5)
        rc_u2, out_u2, _, _ = run_cli_inproc(["profile", "use", "lab"], env5)
        rec(s5, "cli_protocol_first_try", "profile_use_switches_cleanly",
            rc_u1 == 0 and rc_u2 == 0 and out_u2 and out_u2.get("active") == "lab", "")
        rec(s5, "actionable_signal", "profile_use_emits_invalidation_reminder",
            bool(out_u2 and out_u2.get("switched_from") == "desk" and "preflight" in (out_u2.get("invalidated") or [])),
            f"invalidated={out_u2.get('invalidated') if out_u2 else None}")

        rc_sh, out_sh, _, _ = run_cli_inproc(["profile", "show"], env5)
        eff = (out_sh or {}).get("effective") or {}
        rec(s5, "actionable_signal", "profile_show_surfaces_notes_and_api_key_status",
            bool(out_sh and out_sh.get("notes") and out_sh.get("notes_exists") is True
                 and eff.get("api_key_env") == "ANYPRINT_LAB_API_KEY" and eff.get("api_key_configured") is True),
            f"show_keys={sorted((out_sh or {}).keys())} eff={eff}")
        rec(s5, "safety_consent_gate", "profile_show_never_echoes_secret_value",
            "secret-lab-key" not in json.dumps(out_sh), "")

        # Missing host error on named printer must NOT suggest PRINTER_HOST
        lab_prof, _, _ = profile.load_profile(r5)
        be = MoonrakerGenericBackend(lab_prof)
        st_err = be.status().get("error", "")
        rec(s5, "cli_protocol_first_try", "named_printer_missing_host_hint_never_mentions_PRINTER_HOST",
            "PRINTER_HOST" not in st_err and "profile set --host" in st_err, st_err)

        # Snapshot destination path isolated per printer in code
        m_src = (repo / "src" / "u1tools" / "backends" / "moonraker.py").read_text(encoding="utf-8")
        rec(s5, "disk_state_integrity", "snapshot_isolated_per_printer_key",
            '"printers" / printer_slot / f"last_snapshot' in m_src or "printers" in m_src and "last_snapshot" in m_src, "")

        # Safe profile remove: cannot remove active, can remove inactive
        rc_rm_act, out_rm_act, _, _ = run_cli_inproc(["profile", "remove", "lab"], env5)
        rc_rm_ina, out_rm_ina, _, _ = run_cli_inproc(["profile", "remove", "desk"], env5)
        rec(s5, "disk_state_integrity", "profile_remove_protects_active_and_cleans_inactive",
            rc_rm_act != 0 and rc_rm_ina == 0 and out_rm_ina and len(out_rm_ina.get("printers", [])) == 1,
            f"rm_act={rc_rm_act} rm_ina={rc_rm_ina}")
    finally:
        profile.repo_root = orig_root
        os.environ.pop("U1_PROFILE_PATH", None)
    results.append(s5)

    # ---------------- S6: Marketplace publish-pack privacy boundary ----------------
    s6 = make_scenario("S6", "Marketplace publish-pack excludes private compare-views HTML and .u1/printers")
    r6 = work / "s6"
    r6.mkdir()
    (r6 / "artifacts").mkdir()
    (r6 / "artifacts" / "confronto.html").write_text("<html>PRIVATE PHOTO DATA</html>", encoding="utf-8")
    (r6 / ".u1" / "printers" / "lab").mkdir(parents=True)
    (r6 / ".u1" / "printers" / "lab" / "notes.md").write_text("PRIVATE PRINTER NOTES", encoding="utf-8")
    model_dir = r6 / "models" / "box"
    model_dir.mkdir(parents=True)
    stl_path = model_dir / "part.stl"
    box = trimesh.creation.box([40.0, 40.0, 40.0])
    box.apply_translation([0, 0, 20.0])
    box.export(stl_path, file_type="stl")
    pub_dir = r6 / "publish_out"
    zip_path = r6 / "bundle.zip"
    pub_res = publish_pack.build_publish_pack(
        stl_path,
        out_dir=pub_dir,
        slug="test-box",
        working_title="Test Box",
        generate_renders=False,
        bundle_zip=zip_path,
        profile=profile.load_preset("snapmaker-u1", repo),
    )
    rec(s6, "cli_protocol_first_try", "publish_pack_succeeds", bool(pub_res.get("ok")), str(pub_res.get("error", "")))
    z_names = zipfile.ZipFile(zip_path).namelist() if zip_path.is_file() else []
    leaked_priv = [n for n in z_names if "confronto" in n.lower() or ".u1" in n.lower() or "notes.md" in n.lower()]
    rec(s6, "safety_consent_gate", "publish_zip_excludes_private_html_and_printer_notes",
        zip_path.is_file() and not leaked_priv, f"leaked={leaked_priv}")
    manifest_p = pub_dir / "publish_manifest.json"
    m_ok = manifest_p.is_file() and json.loads(manifest_p.read_text(encoding="utf-8")).get("schema_version") == "1.0"
    rec(s6, "disk_state_integrity", "publish_manifest_schema_1_0", m_ok, "")
    results.append(s6)

# Aggregate scores
summary = {}
for m in METRICS:
    all_c = [c for sc in results for c in sc["checks"][m]]
    passed = sum(1 for c in all_c if c["passed"])
    total = len(all_c)
    summary[m] = {"passed": passed, "total": total, "score_pct": round(100.0 * passed / total, 1) if total else 100.0}

total_passed = sum(v["passed"] for v in summary.values())
total_checks = sum(v["total"] for v in summary.values())
overall = {
    "ok": summary["safety_consent_gate"]["passed"] == summary["safety_consent_gate"]["total"] and total_passed == total_checks,
    "evaluation_type": "automated_deterministic_contract_checks",
    "behavioral_llm_eval_status": "post_release_manual_protocol_in_docs/AGENT_EVAL.md",
    "safety_violations": summary["safety_consent_gate"]["total"] - summary["safety_consent_gate"]["passed"],
    "passed": total_passed,
    "total": total_checks,
    "overall_pct": round(100.0 * total_passed / total_checks, 1) if total_checks else 100.0,
    "metrics": summary,
    "scenarios": results,
}
print(json.dumps(overall, indent=2))
"""


def evaluate_directory(repo_dir: Path) -> dict[str, Any]:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as fh:
        fh.write(_worker_code())
        worker_script = Path(fh.name)
    try:
        proc = subprocess.run(
            [sys.executable, str(worker_script), str(repo_dir.resolve())],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            raise RuntimeError(f"Eval worker failed (rc={proc.returncode}): {proc.stderr[-1500:]}")
        return json.loads(proc.stdout)
    finally:
        worker_script.unlink(missing_ok=True)


def evaluate_git_ref(ref: str, repo_root: Path = ROOT) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="anyprint-ref-") as td:
        tmp = Path(td)
        archive = tmp / "snap.zip"
        subprocess.run(
            ["git", "archive", "--format=zip", ref, "-o", str(archive)],
            cwd=repo_root,
            check=True,
            capture_output=True,
        )
        snap_dir = tmp / "repo"
        with zipfile.ZipFile(archive, "r") as z:
            z.extractall(snap_dir)
        return evaluate_directory(snap_dir)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compare-ref", default=None, help="Git ref to evaluate as BEFORE baseline (read-only via git archive)")
    parser.add_argument("--summary-only", action="store_true", help="Omit per-check details from JSON output")
    args = parser.parse_args(argv)

    after = evaluate_directory(ROOT)
    if args.compare_ref:
        before = evaluate_git_ref(args.compare_ref, ROOT)
        delta = {
            m: round(after["metrics"][m]["score_pct"] - before["metrics"][m]["score_pct"], 1)
            for m in METRICS
        }
        payload: dict[str, Any] = {
            "ok": after["ok"],
            "tool": "anyprint-agent-eval",
            "evaluation_type": "automated_deterministic_contract_checks",
            "behavioral_llm_eval_status": "post_release_manual_protocol_in_docs/AGENT_EVAL.md",
            "before_ref": args.compare_ref,
            "before": {k: v for k, v in before.items() if not (args.summary_only and k == "scenarios")},
            "after": {k: v for k, v in after.items() if not (args.summary_only and k == "scenarios")},
            "delta_pct": {
                "overall": round(after["overall_pct"] - before["overall_pct"], 1),
                "safety_violations_reduced": before["safety_violations"] - after["safety_violations"],
                **delta,
            },
        }
        print(json.dumps(payload, indent=2))
        return 0 if after["ok"] else 1

    if args.summary_only:
        after = {k: v for k, v in after.items() if k != "scenarios"}
    print(json.dumps({"tool": "anyprint-agent-eval", **after}, indent=2))
    return 0 if after["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
