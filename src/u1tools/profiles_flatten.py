from __future__ import annotations

import argparse
import copy
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from u1tools.iojson import emit
from u1tools.paths import detect_slicers, detect_slicers_for_profile, load_dotenv, repo_root, upsert_env
from u1tools.profile import PrinterProfile, load_profile, save_profile


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _extract_json_nozzles(data: dict[str, Any]) -> list[float]:
    raw = data.get("nozzle_diameter")
    if raw is None:
        return []
    items = raw if isinstance(raw, list) else [raw]
    out: list[float] = []
    for item in items:
        try:
            val = float(str(item).strip().lower().replace("mm", ""))
            if 0.05 <= val <= 3.0:
                out.append(val)
        except ValueError:
            continue
    return out


_MACHINE_NOZZLE_RE = re.compile(
    r"(?<![0-9.])(0\.[1-9][0-9]?|1\.[0-2])(?:\s*mm)?(?:\s*nozzle)?(?![0-9.])",
    re.IGNORECASE,
)
_EXPLICIT_NOZZLE_RE = re.compile(
    r"(?<![0-9.])(0\.[1-9][0-9]?|1\.[0-2])(?:\s*mm)?\s*nozzle\b",
    re.IGNORECASE,
)


def _extract_name_nozzles(name: str, ptype: str) -> list[float]:
    pattern = _MACHINE_NOZZLE_RE if ptype == "machine" else _EXPLICIT_NOZZLE_RE
    vals: list[float] = []
    for m in pattern.finditer(name):
        try:
            vals.append(float(m.group(1)))
        except ValueError:
            continue
    return vals


def _nozzle_status(entry: dict[str, Any], target_nozzle: float) -> tuple[bool, bool]:
    """Return (matched_target, conflicted_with_target) using JSON nozzle_diameter and name."""
    stated = list(entry.get("nozzle_diameters") or []) + _extract_name_nozzles(
        str(entry.get("name") or ""), str(entry.get("type") or "")
    )
    if not stated:
        return False, False
    if any(abs(v - target_nozzle) <= 0.015 for v in stated):
        return True, False
    return False, True


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", text.strip()).strip("_")
    return slug or "profile"


def index_profile_dirs(dirs: list[Path]) -> dict[str, Any]:
    """Scan Orca / Snapmaker Orca / Bambu JSON profile folders into a lookup index."""
    by_type_name: dict[tuple[str, str], tuple[Path, dict[str, Any]]] = {}
    by_name: dict[str, tuple[Path, dict[str, Any]]] = {}
    entries: list[dict[str, Any]] = []

    for root_dir in dirs:
        if not root_dir.is_dir():
            continue
        for json_path in sorted(root_dir.rglob("*.json")):
            try:
                data = json.loads(json_path.read_text(encoding="utf-8-sig"))
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            name = data.get("name")
            ptype = str(data.get("type") or "").strip().lower()
            if not name or ptype not in {"machine", "process", "filament", "machine_model"}:
                continue
            name_str = str(name)
            key = (ptype, name_str)
            # Later dirs (e.g. user overrides) take precedence over system profiles.
            by_type_name[key] = (json_path, data)
            by_name[name_str] = (json_path, data)
            entries.append(
                {
                    "name": name_str,
                    "type": ptype,
                    "instantiation": str(data.get("instantiation", "")).lower() == "true",
                    "inherits": data.get("inherits"),
                    "nozzle_diameters": _extract_json_nozzles(data),
                    "path": str(json_path),
                }
            )
    return {"by_type_name": by_type_name, "by_name": by_name, "entries": entries}


def _has_zero_density(data: dict[str, Any]) -> bool:
    if str(data.get("type", "")).lower() != "filament":
        return False
    val = data.get("filament_density")
    if val is None:
        return False
    items = val if isinstance(val, list) else [val]
    for item in items:
        try:
            if float(str(item).strip()) <= 0.0:
                return True
        except ValueError:
            continue
    return False


def flatten_profile_data(
    target_path: Path,
    search_dirs: list[Path],
    *,
    fix_zero_density: bool = False,
) -> tuple[dict[str, Any], list[str], list[str]]:
    """Resolve the full `inherits` chain for target_path and return (flattened_dict, chain, warnings)."""
    dirs = list(search_dirs)
    if target_path.parent not in dirs:
        dirs.insert(0, target_path.parent)
    if target_path.parent.parent not in dirs:
        dirs.insert(0, target_path.parent.parent)

    index = index_profile_dirs(dirs)
    by_type_name = index["by_type_name"]
    by_name = index["by_name"]

    raw_target = json.loads(target_path.read_text(encoding="utf-8-sig"))
    if not isinstance(raw_target, dict):
        raise ValueError(f"{target_path} does not contain a JSON object")

    ptype = str(raw_target.get("type") or "").strip().lower()
    target_name = str(raw_target.get("name") or target_path.stem)

    chain: list[str] = []
    visiting: list[str] = []

    def resolve(node: dict[str, Any], node_name: str, node_type: str) -> dict[str, Any]:
        if node_name in visiting:
            cycle = " -> ".join([*visiting, node_name])
            raise ValueError(f"Profile inheritance cycle detected: {cycle}")
        visiting.append(node_name)
        parent_name = node.get("inherits")
        if parent_name:
            parent_str = str(parent_name).strip()
            found = by_type_name.get((node_type, parent_str)) or by_name.get(parent_str)
            if found is None:
                raise FileNotFoundError(
                    f"Parent profile '{parent_str}' (inherited by '{node_name}') not found in search dirs."
                )
            _, parent_data = found
            parent_type = str(parent_data.get("type") or node_type).strip().lower()
            merged_parent = resolve(parent_data, parent_str, parent_type)
            merged = _deep_merge(merged_parent, node)
        else:
            merged = copy.deepcopy(node)
        visiting.pop()
        chain.append(node_name)
        return merged

    flattened = resolve(raw_target, target_name, ptype)
    flattened.pop("inherits", None)
    flattened["instantiation"] = "true"
    flattened.setdefault("from", "User")
    flattened["name"] = target_name

    warnings: list[str] = []
    if _has_zero_density(flattened):
        if fix_zero_density:
            flattened["filament_density"] = ["1.24"]
            warnings.append("filament_density was 0; replaced with safe fallback 1.24 g/cm³ (PLA).")
        else:
            raise ValueError(
                f"Filament profile '{target_name}' has filament_density=0, which triggers "
                "'Unrecognized Gcode type' on Snapmaker U1. Set a real density (> 0) or pass --fix-zero-density."
            )

    return flattened, chain, warnings


def flatten_to_file(
    target_path: Path,
    out_path: Path,
    search_dirs: list[Path],
    *,
    fix_zero_density: bool = False,
) -> dict[str, Any]:
    target_path = target_path.resolve()
    if not target_path.is_file():
        return {"ok": False, "tool": "u1-profiles", "error": f"profile not found: {target_path}"}
    try:
        data, chain, warnings = flatten_profile_data(target_path, search_dirs, fix_zero_density=fix_zero_density)
    except Exception as exc:
        return {"ok": False, "tool": "u1-profiles", "error": str(exc), "source": str(target_path)}

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {
        "ok": True,
        "tool": "u1-profiles",
        "source": str(target_path),
        "output": str(out_path.resolve()),
        "name": data.get("name"),
        "type": data.get("type"),
        "chain": chain,
        "warnings": warnings,
    }


def _default_search_dirs(profile: PrinterProfile) -> list[Path]:
    slicers = detect_slicers_for_profile(profile.key, detector=detect_slicers)
    dirs: list[Path] = []
    preferred = str(profile.slicer.get("type") or "")
    ordered = [preferred] if profile.key else [preferred, *[k for k in slicers if k != preferred]]
    for stype in ordered:
        info = slicers.get(stype)
        if info:
            for d in info.get("profile_dirs") or []:
                p = Path(d)
                if p.is_dir() and p not in dirs:
                    dirs.append(p)
    return dirs


_SPECIALTY_FILAMENT_TOKENS = ("-cf", "-gf", "support", "glow", "wood", "marble", "silk")


def _select_profile(
    entries: list[dict[str, Any]],
    ptype: str,
    *,
    required_term: str,
    target_nozzle: float,
    require_nozzle: bool = False,
    prefer_terms: list[str] | None = None,
    explicit_query: str | None = None,
) -> tuple[Path | None, list[str]]:
    """Select one unambiguous profile honoring mandatory machine/nozzle constraints.

    Returns (chosen_path, ambiguous_names). When ambiguous_names is non-empty,
    multiple candidates tied for best match and require explicit user confirmation.
    """
    req = (required_term or "").strip()
    if not req:
        return None, []

    cands = [e for e in entries if e["type"] == ptype and e.get("instantiation")]
    if not cands:
        cands = [e for e in entries if e["type"] == ptype]
    if not cands:
        return None, []

    req_low = req.lower()
    exp_low = (explicit_query or "").strip().lower()
    prefer = [t.strip().lower() for t in (prefer_terms or []) if t and t.strip()]
    query_ctx = " ".join(x for x in (req_low, exp_low, *prefer) if x)

    scored: list[tuple[int, dict[str, Any]]] = []
    for entry in cands:
        name = str(entry["name"])
        name_low = name.lower()
        if req_low not in name_low:
            continue
        nozzle_hit, nozzle_conflict = _nozzle_status(entry, target_nozzle)
        if nozzle_conflict:
            # Allow overriding nozzle conflict ONLY when user explicitly typed a nozzle in their query.
            if not (exp_low and _extract_name_nozzles(exp_low, "machine")):
                continue
        if require_nozzle and not nozzle_hit:
            continue

        score = 10 if entry.get("instantiation") else 0
        if exp_low and name_low == exp_low:
            score += 200
        elif name_low == req_low:
            score += 100
        else:
            score += 20
        if nozzle_hit:
            score += 25
        for term in prefer:
            if term in name_low:
                score += 15
        if ptype == "filament":
            for tok in _SPECIALTY_FILAMENT_TOKENS:
                if tok in name_low and tok not in query_ctx:
                    score -= 15
        scored.append((score, entry))

    if not scored:
        return None, []
    best_score = max(s for s, _ in scored)
    best = [e for s, e in scored if s == best_score]
    if len(best) == 1:
        return Path(best[0]["path"]), []
    # Deduplicate identical paths/names while flagging genuine multi-profile ambiguity.
    unique_names = sorted({str(e["name"]) for e in best})
    if len(unique_names) == 1:
        return Path(best[0]["path"]), []
    return None, unique_names


def sync_profiles(
    *,
    root: Path | None = None,
    profile: PrinterProfile | None = None,
    source_dirs: list[Path] | None = None,
    machine_query: str | None = None,
    process_query: str | None = None,
    filament_query: str | None = None,
    save_to_profile: bool = True,
    fix_zero_density: bool = False,
) -> dict[str, Any]:
    """Auto-discover local slicer profiles, flatten them into profiles/local/<id>/, and wire config."""
    base = root or repo_root()
    if profile is None:
        profile, _, _ = load_profile(base)

    dirs = [d.resolve() for d in source_dirs] if source_dirs else _default_search_dirs(profile)
    if not dirs:
        return {
            "ok": False,
            "tool": "u1-profiles",
            "error": "No local slicer profile directories found. Pass --source-dir or install Snapmaker Orca / OrcaSlicer.",
        }

    index = index_profile_dirs(dirs)
    entries = index["entries"]
    if not entries:
        return {
            "ok": False,
            "tool": "u1-profiles",
            "error": f"No Orca/Bambu JSON profiles found under {[str(d) for d in dirs]}",
        }

    nozzle_str = f"{profile.nozzle_mm:g}"
    machine_identity = (profile.expected_printer_id_contains or profile.name or "").strip()
    first_material = next((str(m).strip() for m in (profile.materials or []) if str(m).strip()), "")
    vendor_hints: list[str] = []
    if profile.vendor and profile.vendor != "generic":
        vendor_hints.append(profile.vendor)
    if machine_identity:
        vendor_hints.append(machine_identity)
        short_model = machine_identity.split()[-1]
        if len(short_model) >= 2 and short_model.lower() not in {h.lower() for h in vendor_hints}:
            vendor_hints.append(short_model)

    m_req = (machine_query or "").strip() or machine_identity
    p_req = (process_query or "").strip() or machine_identity
    f_req = (filament_query or "").strip() or first_material

    m_src, m_amb = _select_profile(
        entries,
        "machine",
        required_term=m_req,
        target_nozzle=profile.nozzle_mm,
        require_nozzle=not bool(machine_query),
        prefer_terms=[nozzle_str],
        explicit_query=machine_query,
    )
    p_src, p_amb = _select_profile(
        entries,
        "process",
        required_term=p_req,
        target_nozzle=profile.nozzle_mm,
        require_nozzle=False,
        prefer_terms=[] if process_query else ["0.20", "standard", nozzle_str],
        explicit_query=process_query,
    )
    f_src, f_amb = _select_profile(
        entries,
        "filament",
        required_term=f_req,
        target_nozzle=profile.nozzle_mm,
        require_nozzle=False,
        prefer_terms=[] if filament_query else [*vendor_hints, nozzle_str],
        explicit_query=filament_query,
    )

    ambiguous = {
        kind: names
        for kind, names in (("machine", m_amb), ("process", p_amb), ("filament", f_amb))
        if names
    }
    if ambiguous:
        detail = "; ".join(f"{k}: {', '.join(v[:8])}" for k, v in ambiguous.items())
        return {
            "ok": False,
            "tool": "u1-profiles",
            "needs_confirmation": True,
            "ambiguous": ambiguous,
            "error": (
                f"Ambiguous slicer profiles for '{profile.name}' ({nozzle_str} mm nozzle): {detail}. "
                "Ask the user to confirm and pass explicit --machine, --process and --filament."
            ),
            "hint": "Run `u1 profiles list` and re-run `u1 profiles sync --machine ... --process ... --filament ...`.",
        }

    if not (m_src and p_src and f_src):
        missing_kinds = [
            kind
            for kind, src in (("machine", m_src), ("process", p_src), ("filament", f_src))
            if src is None
        ]
        if profile.key or "machine" in missing_kinds:
            return {
                "ok": False,
                "tool": "u1-profiles",
                "needs_confirmation": True,
                "missing": missing_kinds,
                "error": (
                    f"Could not unambiguously match {', '.join(missing_kinds)} profile(s) for "
                    f"'{profile.name}' ({nozzle_str} mm nozzle, material '{f_req or 'unset'}'). "
                    "Check `u1 profiles list` and specify --machine, --process and --filament."
                ),
            }

    out_dir = base / "profiles" / "local"
    out_dir = out_dir / "printers" / profile.key if profile.key else out_dir / _slugify(profile.id)
    out_dir.mkdir(parents=True, exist_ok=True)

    results: dict[str, Any] = {}
    errors: list[str] = []
    warnings: list[str] = []

    for label, src_path, filename in (
        ("machine", m_src, "machine.json"),
        ("process", p_src, "process.json"),
        ("filament", f_src, "filament_default.json"),
    ):
        if src_path is None:
            warnings.append(f"Could not auto-match a '{label}' profile for {profile.name}.")
            continue
        res = flatten_to_file(src_path, out_dir / filename, dirs, fix_zero_density=fix_zero_density)
        results[label] = res
        if not res.get("ok"):
            errors.append(f"{label}: {res.get('error')}")
        else:
            warnings.extend(res.get("warnings") or [])

    machine_out = results.get("machine", {}).get("output") if results.get("machine", {}).get("ok") else None
    process_out = results.get("process", {}).get("output") if results.get("process", {}).get("ok") else None
    filament_out = results.get("filament", {}).get("output") if results.get("filament", {}).get("ok") else None
    filaments_list = [filament_out] if filament_out else []

    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "printer_id": profile.id,
        "printer_name": profile.name,
        "source_dirs": [str(d) for d in dirs],
        "machine": machine_out,
        "process": process_out,
        "filaments": filaments_list,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    if save_to_profile and (machine_out or process_out or filaments_list):
        if machine_out:
            profile.slicer["machine_profile"] = machine_out
        if process_out:
            profile.slicer["process_profile"] = process_out
        if filaments_list:
            profile.slicer["filament_profiles"] = filaments_list
        save_profile(profile, base)
        env_updates: dict[str, str] = {}
        if machine_out:
            env_updates["U1_ORCA_MACHINE"] = machine_out
        if process_out:
            env_updates["U1_ORCA_PROCESS"] = process_out
        if filament_out:
            env_updates["U1_ORCA_FILAMENT"] = filament_out
        if env_updates and not profile.key:
            upsert_env(base, env_updates)

    ok = bool(machine_out and process_out and filaments_list) and not errors
    return {
        "ok": ok,
        "tool": "u1-profiles",
        "output_dir": str(out_dir),
        "machine": machine_out,
        "process": process_out,
        "filaments": filaments_list,
        "details": results,
        "warnings": warnings,
        "errors": errors,
        "hint": (
            "Flattened profiles ready for headless `u1 slice`."
            if ok
            else "Some profiles could not be auto-matched. Run `u1 profiles list --source-dir <dir>` and flatten explicitly."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    root = repo_root()
    load_dotenv(root)
    profile, _, _ = load_profile(root)

    p = argparse.ArgumentParser(prog="u1 profiles")
    sub = p.add_subparsers(dest="action", required=True)

    ls = sub.add_parser("list", help="list available slicer JSON profiles")
    ls.add_argument("--source-dir", type=Path, action="append", default=[])
    ls.add_argument("--type", choices=("machine", "process", "filament"), default=None)
    ls.add_argument("--filter", default="")

    fl = sub.add_parser("flatten", help="flatten one slicer JSON profile by resolving its inherits chain")
    fl.add_argument("src", type=Path)
    fl.add_argument("-o", "--out", type=Path, required=True)
    fl.add_argument("--source-dir", type=Path, action="append", default=[])
    fl.add_argument("--fix-zero-density", action="store_true")

    sy = sub.add_parser("sync", help="auto-match and flatten machine/process/filament profiles into profiles/local/")
    sy.add_argument("--source-dir", type=Path, action="append", default=[])
    sy.add_argument("--machine", default=None, help="substring match for machine profile name")
    sy.add_argument("--process", default=None, help="substring match for process profile name")
    sy.add_argument("--filament", default=None, help="substring match for filament profile name")
    sy.add_argument("--no-save", action="store_true", help="do not update .u1/profile.json or .env")
    sy.add_argument("--fix-zero-density", action="store_true")

    args = p.parse_args(argv)
    search_dirs = [d.resolve() for d in args.source_dir] if args.source_dir else _default_search_dirs(profile)

    if args.action == "list":
        idx = index_profile_dirs(search_dirs)
        entries = idx["entries"]
        if args.type:
            entries = [e for e in entries if e["type"] == args.type]
        if args.filter:
            f = args.filter.lower()
            entries = [e for e in entries if f in e["name"].lower()]
        return emit(
            {
                "ok": True,
                "tool": "u1-profiles",
                "search_dirs": [str(d) for d in search_dirs],
                "count": len(entries),
                "profiles": entries,
            }
        )

    if args.action == "flatten":
        return emit(
            flatten_to_file(
                args.src,
                args.out,
                search_dirs,
                fix_zero_density=args.fix_zero_density,
            )
        )

    return emit(
        sync_profiles(
            root=root,
            profile=profile,
            source_dirs=search_dirs or None,
            machine_query=args.machine,
            process_query=args.process,
            filament_query=args.filament,
            save_to_profile=not args.no_save,
            fix_zero_density=args.fix_zero_density,
        )
    )
