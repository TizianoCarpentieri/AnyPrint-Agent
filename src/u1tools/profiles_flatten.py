from __future__ import annotations

import argparse
import copy
import json
import os
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from u1tools.iojson import emit
from u1tools.paths import detect_slicers, detect_slicers_for_profile, load_dotenv, repo_root, upsert_env
from u1tools.profile import PrinterProfile, load_profile, profile_path, save_profile


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _dedupe_floats(vals: list[float], tol: float = 0.015) -> list[float]:
    out: list[float] = []
    for v in vals:
        if not any(abs(v - x) <= tol for x in out):
            out.append(v)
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
    return _dedupe_floats(out)


def _extract_compatible_printers(data: dict[str, Any]) -> list[str]:
    raw = data.get("compatible_printers")
    if raw is None:
        return []
    items = raw if isinstance(raw, list) else [raw]
    return [str(item).strip() for item in items if str(item).strip()]


_MACHINE_NOZZLE_RE = re.compile(
    r"(?<![0-9.])(0\.[1-9][0-9]?|1\.[0-2])(?:\s*mm)?(?:\s*nozzle)?(?![0-9.])",
    re.IGNORECASE,
)
_EXPLICIT_NOZZLE_RE = re.compile(
    r"(?<![0-9.])(0\.[1-9][0-9]?|1\.[0-2])(?:\s*mm)?\s*nozzle\b",
    re.IGNORECASE,
)
_COND_NOZZLE_EQ_RE = re.compile(
    r"nozzle_diameter(?:\[\d+\])?\s*(?<![!=<>])==(?!=)\s*[\"']?(0\.[1-9][0-9]?|1\.[0-2])[\"']?",
    re.IGNORECASE,
)
_COND_MODEL_EQ_RE = re.compile(
    r"printer_model\s*(?<![!=<>])==(?!=)\s*[\"']([^\"']+)[\"']",
    re.IGNORECASE,
)
_KNOWN_OTHER_PRINTER_PATTERNS = (
    "bambu lab",
    "bbl ",
    "x1 carbon",
    "x1c",
    "p1s",
    "p1p",
    "a1 mini",
    "prusa mk",
    "prusa xl",
    "prusa mini",
    "prusa core",
    "ender-3",
    "ender 3",
    "creality k1",
    "voron 2.4",
    "voron 0",
    "snapmaker u1",
    "snapmaker j1",
    "snapmaker artisan",
    "qidi ",
    "anycubic ",
    "elegoo ",
)


def _extract_name_nozzles(name: str, ptype: str) -> list[float]:
    if ptype == "machine":
        matches = _MACHINE_NOZZLE_RE.findall(name)
    else:
        matches = list(_EXPLICIT_NOZZLE_RE.findall(name))
        if "@" in name:
            # In Orca/Bambu process & filament names, numbers after '@' identify the printer/nozzle, not layer height.
            after_at = name.split("@", 1)[1]
            matches.extend(_MACHINE_NOZZLE_RE.findall(after_at))
    vals: list[float] = []
    for raw in matches:
        try:
            vals.append(float(raw))
        except ValueError:
            continue
    return _dedupe_floats(vals)


def _extract_condition_nozzles(cond: str) -> list[float]:
    if not cond:
        return []
    vals: list[float] = []
    for raw in _COND_NOZZLE_EQ_RE.findall(cond):
        try:
            vals.append(float(raw))
        except ValueError:
            continue
    return _dedupe_floats(vals)


def _extract_condition_models(cond: str) -> list[str]:
    if not cond:
        return []
    return [m.strip() for m in _COND_MODEL_EQ_RE.findall(cond) if m.strip()]


def _clean_machine_identity(raw: str) -> str:
    cleaned = re.sub(r"\s*\([^)]*(?:template|klipper|slicer-first)[^)]*\)\s*", " ", raw or "", flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", cleaned).strip()


def _machine_aliases(profile: PrinterProfile, machine_identity: str) -> list[str]:
    aliases: list[str] = []
    ident = _clean_machine_identity(machine_identity).lower()
    if ident:
        aliases.append(ident)
    cleaned_name = _clean_machine_identity(profile.name).lower()
    if cleaned_name and cleaned_name not in aliases:
        aliases.append(cleaned_name)
    if ident:
        parts = [p for p in re.split(r"[\s/_-]+", ident) if p]
        if len(parts) >= 2:
            tail = parts[-1]
            # Model code alias like "u1" for "Snapmaker U1" or "mk4" for "Prusa MK4" (must contain a digit).
            if len(tail) >= 2 and any(ch.isdigit() for ch in tail) and tail not in aliases:
                aliases.append(tail)
    return aliases


def _text_matches_alias(text: str, aliases: list[str]) -> bool:
    low = (text or "").strip().lower()
    if not low or not aliases:
        return False
    for alias in aliases:
        if not alias:
            continue
        if " " in alias:
            if alias in low:
                return True
        else:
            if re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", low):
                return True
    return False


def _nozzle_match_detail(
    *,
    name: str,
    ptype: str,
    json_nozzles: list[float],
    target_nozzle: float,
    compatible_printers: list[str] | None = None,
    compatible_condition: str = "",
) -> tuple[bool, bool, str | None]:
    """Return (matched_target, conflicted, reason) using effective JSON nozzle, name, and compatibility rules."""
    tol = 0.015
    json_vals = _dedupe_floats(list(json_nozzles or []))
    name_vals = _extract_name_nozzles(name, ptype)

    # 1. Internal contradiction: profile name states one nozzle while effective JSON nozzle_diameter states another.
    if json_vals and name_vals:
        name_matches_json = all(any(abs(nv - jv) <= tol for jv in json_vals) for nv in name_vals)
        json_matches_name = all(any(abs(jv - nv) <= tol for nv in name_vals) for jv in json_vals)
        if not (name_matches_json and json_matches_name):
            return (
                False,
                True,
                f"nozzle mismatch between profile name ({name_vals}) and effective JSON nozzle_diameter ({json_vals})",
            )

    # 2. Effective JSON nozzle_diameter vs target_nozzle (mandatory physical check).
    if json_vals:
        if not all(abs(jv - target_nozzle) <= tol for jv in json_vals):
            return (
                False,
                True,
                f"effective JSON nozzle_diameter {json_vals} does not match printer nozzle {target_nozzle:g} mm",
            )

    # 3. Profile name nozzle vs target_nozzle (mandatory physical check).
    if name_vals:
        if not all(abs(nv - target_nozzle) <= tol for nv in name_vals):
            return (
                False,
                True,
                f"profile name nozzle {name_vals} does not match printer nozzle {target_nozzle:g} mm",
            )

    # 4. Compatible printers list / condition nozzle checks (for process & filament).
    compat_hit = False
    compat_list = [c for c in (compatible_printers or []) if c]
    if compat_list:
        compat_nozzles_per_item = [_extract_name_nozzles(c, "machine") for c in compat_list]
        non_empty = [vals for vals in compat_nozzles_per_item if vals]
        if non_empty and len(non_empty) == len(compat_list):
            if any(all(abs(v - target_nozzle) <= tol for v in vals) for vals in non_empty):
                compat_hit = True
            else:
                return (
                    False,
                    True,
                    f"compatible_printers only allow nozzles {non_empty}, not {target_nozzle:g} mm",
                )

    cond_nozzles = _extract_condition_nozzles(compatible_condition)
    if cond_nozzles:
        if any(abs(v - target_nozzle) <= tol for v in cond_nozzles):
            compat_hit = True
        else:
            return (
                False,
                True,
                f"compatible_printers_condition restricts nozzle to {cond_nozzles}, not {target_nozzle:g} mm",
            )

    matched = bool(json_vals or name_vals or compat_hit)
    return matched, False, None


def _nozzle_status(entry: dict[str, Any], target_nozzle: float) -> tuple[bool, bool]:
    """Return (matched_target, conflicted_with_target) using effective JSON nozzle_diameter and name."""
    json_nozzles = entry.get("effective_nozzle_diameters")
    if json_nozzles is None:
        json_nozzles = entry.get("nozzle_diameters") or []
    matched, conflicted, _ = _nozzle_match_detail(
        name=str(entry.get("name") or ""),
        ptype=str(entry.get("type") or ""),
        json_nozzles=list(json_nozzles),
        target_nozzle=target_nozzle,
        compatible_printers=list(entry.get("effective_compatible_printers") or entry.get("compatible_printers") or []),
        compatible_condition=str(
            entry.get("effective_compatible_condition")
            or entry.get("compatible_printers_condition")
            or ""
        ),
    )
    return matched, conflicted


def _machine_compatibility_detail(
    entry: dict[str, Any],
    ptype: str,
    *,
    machine_identity: str,
    aliases: list[str],
    selected_machine_name: str | None = None,
    target_nozzle: float | None = None,
) -> tuple[bool, bool, str | None]:
    """Return (matched_machine, conflicted_machine, reason) enforcing physical printer identity."""
    ident = _clean_machine_identity(machine_identity)
    if not ident:
        return False, False, None

    eff_aliases = list(aliases or [ident.lower()])
    if selected_machine_name:
        sel_low = selected_machine_name.strip().lower()
        if sel_low and sel_low not in eff_aliases:
            eff_aliases.append(sel_low)

    name = str(entry.get("name") or "")
    name_low = name.lower()
    printer_model = str(entry.get("effective_printer_model") or entry.get("printer_model") or "").strip()
    compat_printers = list(entry.get("effective_compatible_printers") or entry.get("compatible_printers") or [])
    compat_cond = str(
        entry.get("effective_compatible_condition")
        or entry.get("compatible_printers_condition")
        or ""
    ).strip()

    # 1. Effective printer_model check (if declared directly or via inheritance).
    if printer_model:
        pm_matches = _text_matches_alias(printer_model, eff_aliases) or _text_matches_alias(ident, [printer_model.lower()])
        if not pm_matches:
            return (
                False,
                True,
                f"effective printer_model '{printer_model}' does not match active printer '{ident}'",
            )

    # 2. Effective compatible_printers list check (machine + nozzle coupled on the same entry).
    compat_matches = False
    if compat_printers:
        matched_printer_entries = [cp for cp in compat_printers if _text_matches_alias(cp, eff_aliases)]
        if not matched_printer_entries:
            return (
                False,
                True,
                f"compatible_printers {compat_printers[:4]} do not include active printer '{ident}'",
            )
        if target_nozzle is not None:
            nozzle_ok = False
            for cp in matched_printer_entries:
                cp_nozzles = _extract_name_nozzles(cp, "machine")
                if not cp_nozzles or all(abs(v - target_nozzle) <= 0.015 for v in cp_nozzles):
                    nozzle_ok = True
                    break
            if not nozzle_ok:
                return (
                    False,
                    True,
                    f"compatible_printers for '{ident}' ({matched_printer_entries[:4]}) do not match {target_nozzle:g} mm nozzle",
                )
        compat_matches = True

    # 3. Effective compatible_printers_condition positive printer_model== checks.
    cond_models = _extract_condition_models(compat_cond)
    if cond_models:
        cond_matches = any(
            _text_matches_alias(cm, eff_aliases) or _text_matches_alias(ident, [cm.lower()])
            for cm in cond_models
        )
        if not cond_matches:
            return (
                False,
                True,
                f"compatible_printers_condition restricts printer_model to {cond_models}, not '{ident}'",
            )
        compat_matches = True

    # 4. Explicit '@Printer' suffix check in process/filament/machine names.
    at_matches = False
    if "@" in name:
        after_at = name.split("@", 1)[1].strip()
        if after_at:
            if _text_matches_alias(after_at, eff_aliases):
                at_matches = True
            else:
                return (
                    False,
                    True,
                    f"profile target '@{after_at}' belongs to another printer, not '{ident}'",
                )

    # 5. Machine-type and process-type identity checks.
    ident_low = ident.lower()
    name_matches_ident = ident_low in name_low or _text_matches_alias(name, [ident_low])
    if ptype == "machine":
        if not (name_matches_ident or (printer_model and _text_matches_alias(printer_model, [ident_low]))):
            return (
                False,
                True,
                f"machine profile '{name}' does not match active printer '{ident}'",
            )
        return True, False, None

    if ptype == "process":
        if name_matches_ident or at_matches or compat_matches or bool(printer_model):
            return True, False, None
        return (
            False,
            True,
            f"process profile '{name}' does not declare compatibility with active printer '{ident}'",
        )

    # 6. Filament-type check: generic filaments are allowed, but other-printer bindings are rejected.
    for pat in _KNOWN_OTHER_PRINTER_PATTERNS:
        if pat in name_low and pat not in ident_low and not _text_matches_alias(pat, eff_aliases):
            return (
                False,
                True,
                f"filament profile '{name}' references another printer ('{pat.strip()}'), not '{ident}'",
            )
    matched = bool(name_matches_ident or at_matches or compat_matches or printer_model)
    return matched, False, None


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", text.strip()).strip("_")
    return slug or "profile"


def _resolve_node_in_index(
    node: dict[str, Any],
    node_name: str,
    node_type: str,
    by_type_name: dict[tuple[str, str], tuple[Path, dict[str, Any]]],
    by_name: dict[str, tuple[Path, dict[str, Any]]],
    *,
    memo: dict[tuple[str, str], tuple[dict[str, Any], list[str]]] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    visiting: list[str] = []

    def resolve(cur: dict[str, Any], cur_name: str, cur_type: str) -> tuple[dict[str, Any], list[str]]:
        cache_key = (cur_type, cur_name)
        if memo is not None and cache_key in memo:
            cached_data, cached_chain = memo[cache_key]
            return copy.deepcopy(cached_data), list(cached_chain)
        if cur_name in visiting:
            cycle = " -> ".join([*visiting, cur_name])
            raise ValueError(f"Profile inheritance cycle detected: {cycle}")
        visiting.append(cur_name)
        parent_name = cur.get("inherits")
        if parent_name:
            parent_str = str(parent_name).strip()
            found = by_type_name.get((cur_type, parent_str)) or by_name.get(parent_str)
            if found is None:
                visiting.pop()
                raise FileNotFoundError(
                    f"Parent profile '{parent_str}' (inherited by '{cur_name}') not found in search dirs."
                )
            _, parent_data = found
            parent_type = str(parent_data.get("type") or cur_type).strip().lower()
            merged_parent, parent_chain = resolve(parent_data, parent_str, parent_type)
            merged = _deep_merge(merged_parent, cur)
            chain = [*parent_chain, cur_name]
        else:
            merged = copy.deepcopy(cur)
            chain = [cur_name]
        visiting.pop()
        if memo is not None:
            memo[cache_key] = (copy.deepcopy(merged), list(chain))
        return merged, chain

    return resolve(node, node_name, node_type)


def index_profile_dirs(dirs: list[Path]) -> dict[str, Any]:
    """Scan Orca / Snapmaker Orca / Bambu JSON profile folders into a lookup index with inherited fields."""
    by_type_name: dict[tuple[str, str], tuple[Path, dict[str, Any]]] = {}
    by_name: dict[str, tuple[Path, dict[str, Any]]] = {}
    raw_entries: list[tuple[Path, dict[str, Any], str, str]] = []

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
            raw_entries.append((json_path, data, name_str, ptype))

    memo: dict[tuple[str, str], tuple[dict[str, Any], list[str]]] = {}
    entries: list[dict[str, Any]] = []
    for json_path, data, name_str, ptype in raw_entries:
        effective = data
        inheritance_error: str | None = None
        if data.get("inherits"):
            try:
                effective, _ = _resolve_node_in_index(
                    data, name_str, ptype, by_type_name, by_name, memo=memo
                )
            except Exception as exc:
                inheritance_error = str(exc)

        raw_nozzles = _extract_json_nozzles(data)
        eff_nozzles = _extract_json_nozzles(effective)
        entries.append(
            {
                "name": name_str,
                "type": ptype,
                "instantiation": str(data.get("instantiation", "")).lower() == "true",
                "inherits": data.get("inherits"),
                "nozzle_diameters": raw_nozzles,
                "effective_nozzle_diameters": eff_nozzles,
                "effective_printer_model": str(effective.get("printer_model") or "").strip(),
                "effective_compatible_printers": _extract_compatible_printers(effective),
                "effective_compatible_condition": str(
                    effective.get("compatible_printers_condition") or ""
                ).strip(),
                "inheritance_error": inheritance_error,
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


_CLI_SUPPORTED_FROM = frozenset({"system", "user", "project", "normal", "default"})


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

    flattened, chain = _resolve_node_in_index(
        raw_target, target_name, ptype, by_type_name, by_name
    )
    flattened.pop("inherits", None)
    flattened["instantiation"] = "true"
    flattened["name"] = target_name

    warnings: list[str] = []
    raw_from = str(flattened.get("from") or "").strip()
    if not raw_from:
        flattened["from"] = "User"
    elif raw_from.lower() not in _CLI_SUPPORTED_FROM:
        flattened["from"] = "system"
        warnings.append(
            f"Normalized unsupported vendor 'from': '{raw_from}' to 'system' for CLI slicer compatibility."
        )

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
    machine_identity: str | None = None,
    machine_aliases: list[str] | None = None,
    selected_machine_name: str | None = None,
    rejected_out: list[dict[str, str]] | None = None,
) -> tuple[Path | None, list[str]]:
    """Select one unambiguous profile honoring mandatory physical machine and nozzle constraints.

    Explicit queries narrow ambiguity among physically compatible candidates; they NEVER
    bypass machine identity, effective (post-inheritance) nozzle diameter, or name-vs-JSON
    nozzle consistency checks.
    """
    req = (required_term or "").strip()
    exp = (explicit_query or "").strip()
    if not req and not exp:
        return None, []

    cands = [e for e in entries if e["type"] == ptype and e.get("instantiation")]
    if not cands:
        cands = [e for e in entries if e["type"] == ptype]
    if not cands:
        return None, []

    req_low = req.lower()
    exp_low = exp.lower()
    prefer = [t.strip().lower() for t in (prefer_terms or []) if t and t.strip()]
    query_ctx = " ".join(x for x in (req_low, exp_low, *prefer) if x)

    eff_machine_ident = (
        _clean_machine_identity(machine_identity)
        if machine_identity is not None
        else (_clean_machine_identity(req) if ptype in {"machine", "process"} else "")
    )
    eff_aliases = list(machine_aliases or ([eff_machine_ident.lower()] if eff_machine_ident else []))

    scored: list[tuple[int, dict[str, Any]]] = []
    for entry in cands:
        name = str(entry["name"])
        name_low = name.lower()

        if exp_low and exp_low not in name_low:
            continue
        if ptype == "filament":
            if req_low and req_low not in name_low:
                continue
        else:
            # For machine/process, match either the required term directly OR effective machine metadata.
            eff_pm = str(entry.get("effective_printer_model") or entry.get("printer_model") or "").lower()
            eff_cp = [str(c).lower() for c in (entry.get("effective_compatible_printers") or entry.get("compatible_printers") or [])]
            has_req = (
                not req_low
                or req_low in name_low
                or (eff_pm and req_low in eff_pm)
                or any(req_low in cp for cp in eff_cp)
                or (ptype == "process" and "@" in name_low and _text_matches_alias(name_low.split("@", 1)[1], eff_aliases))
            )
            if not has_req:
                if exp_low and rejected_out is not None:
                    rejected_out.append(
                        {
                            "type": ptype,
                            "name": name,
                            "reason": f"does not belong to active printer '{eff_machine_ident or req}'",
                        }
                    )
                continue

        # Mandatory physical machine identity check (never bypassed by explicit_query).
        if eff_machine_ident:
            m_hit, m_conflict, m_reason = _machine_compatibility_detail(
                entry,
                ptype,
                machine_identity=eff_machine_ident,
                aliases=eff_aliases,
                selected_machine_name=selected_machine_name,
                target_nozzle=target_nozzle,
            )
            if m_conflict:
                if rejected_out is not None:
                    rejected_out.append({"type": ptype, "name": name, "reason": m_reason or "machine mismatch"})
                continue
        else:
            m_hit = False

        # Mandatory physical nozzle check using effective (post-inheritance) JSON + name (never bypassed).
        eff_json_nozzles = entry.get("effective_nozzle_diameters")
        if eff_json_nozzles is None:
            eff_json_nozzles = entry.get("nozzle_diameters") or []
        nozzle_hit, nozzle_conflict, n_reason = _nozzle_match_detail(
            name=name,
            ptype=ptype,
            json_nozzles=list(eff_json_nozzles),
            target_nozzle=target_nozzle,
            compatible_printers=list(
                entry.get("effective_compatible_printers") or entry.get("compatible_printers") or []
            ),
            compatible_condition=str(
                entry.get("effective_compatible_condition")
                or entry.get("compatible_printers_condition")
                or ""
            ),
        )
        if nozzle_conflict:
            if rejected_out is not None:
                rejected_out.append({"type": ptype, "name": name, "reason": n_reason or "nozzle mismatch"})
            continue
        if require_nozzle and not nozzle_hit:
            if exp_low and rejected_out is not None:
                rejected_out.append(
                    {
                        "type": ptype,
                        "name": name,
                        "reason": f"does not declare matching {target_nozzle:g} mm nozzle",
                    }
                )
            continue

        score = 10 if entry.get("instantiation") else 0
        if exp_low and name_low == exp_low:
            score += 200
        elif req_low and name_low == req_low:
            score += 100
        else:
            score += 20
        if m_hit:
            score += 10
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
    unique_names = sorted({str(e["name"]) for e in best})
    if len(unique_names) == 1:
        return Path(best[0]["path"]), []
    return None, unique_names


def _validate_flattened_profile(
    data: dict[str, Any],
    ptype: str,
    *,
    profile: PrinterProfile,
    machine_identity: str,
    aliases: list[str],
    selected_machine_name: str | None = None,
) -> list[str]:
    """Post-inheritance validation of flattened JSON before transactional commit."""
    errors: list[str] = []
    name = str(data.get("name") or "")
    json_nozzles = _extract_json_nozzles(data)
    compat_printers = _extract_compatible_printers(data)
    compat_cond = str(data.get("compatible_printers_condition") or "").strip()

    nozzle_hit, nozzle_conflict, n_reason = _nozzle_match_detail(
        name=name,
        ptype=ptype,
        json_nozzles=json_nozzles,
        target_nozzle=profile.nozzle_mm,
        compatible_printers=compat_printers,
        compatible_condition=compat_cond,
    )
    if nozzle_conflict:
        errors.append(f"{ptype} '{name}': {n_reason}")
    elif ptype == "machine" and not nozzle_hit:
        errors.append(
            f"machine '{name}': flattened profile does not declare matching {profile.nozzle_mm:g} mm nozzle"
        )

    pseudo_entry = {
        "name": name,
        "type": ptype,
        "effective_printer_model": str(data.get("printer_model") or "").strip(),
        "effective_compatible_printers": compat_printers,
        "effective_compatible_condition": compat_cond,
    }
    _, m_conflict, m_reason = _machine_compatibility_detail(
        pseudo_entry,
        ptype,
        machine_identity=machine_identity,
        aliases=aliases,
        selected_machine_name=selected_machine_name,
        target_nozzle=profile.nozzle_mm,
    )
    if m_conflict:
        errors.append(f"{ptype} '{name}': {m_reason}")

    return errors


def _snapshot_file(path: Path) -> bytes | None:
    return path.read_bytes() if path.is_file() else None


def _restore_file(path: Path, data: bytes | None) -> None:
    if data is None:
        try:
            if path.is_file():
                path.unlink()
        except OSError:
            pass
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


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
    """Auto-discover local slicer profiles, validate inherited constraints, and commit transactionally."""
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
    raw_identity = (profile.expected_printer_id_contains or profile.name or "").strip()
    machine_identity = _clean_machine_identity(raw_identity) or raw_identity
    aliases = _machine_aliases(profile, machine_identity)
    first_material = next((str(m).strip() for m in (profile.materials or []) if str(m).strip()), "")
    vendor_hints: list[str] = []
    if profile.vendor and profile.vendor not in {"generic", "generic-klipper"}:
        vendor_hints.append(profile.vendor)
    for alias in aliases:
        if alias not in {h.lower() for h in vendor_hints}:
            vendor_hints.append(alias)

    rejected: list[dict[str, str]] = []

    m_src, m_amb = _select_profile(
        entries,
        "machine",
        required_term=machine_identity,
        target_nozzle=profile.nozzle_mm,
        require_nozzle=True,
        prefer_terms=[nozzle_str],
        explicit_query=machine_query,
        machine_identity=machine_identity,
        machine_aliases=aliases,
        rejected_out=rejected,
    )
    selected_machine_name: str | None = None
    if m_src is not None:
        for e in entries:
            if Path(e["path"]) == m_src and e["type"] == "machine":
                selected_machine_name = str(e["name"])
                break

    p_src, p_amb = _select_profile(
        entries,
        "process",
        required_term=machine_identity,
        target_nozzle=profile.nozzle_mm,
        require_nozzle=False,
        prefer_terms=[] if process_query else ["0.20", "standard", nozzle_str],
        explicit_query=process_query,
        machine_identity=machine_identity,
        machine_aliases=aliases,
        selected_machine_name=selected_machine_name,
        rejected_out=rejected,
    )
    f_req = (filament_query or "").strip() or first_material
    f_src, f_amb = _select_profile(
        entries,
        "filament",
        required_term=f_req,
        target_nozzle=profile.nozzle_mm,
        require_nozzle=False,
        prefer_terms=[] if filament_query else [*vendor_hints, nozzle_str],
        explicit_query=filament_query,
        machine_identity=machine_identity,
        machine_aliases=aliases,
        selected_machine_name=selected_machine_name,
        rejected_out=rejected,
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
            "rejected": rejected,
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
        rej_summary = (
            " Rejected incompatible candidates: "
            + "; ".join(f"{r['type']} '{r['name']}' ({r['reason']})" for r in rejected[:6])
            + "."
            if rejected
            else ""
        )
        return {
            "ok": False,
            "tool": "u1-profiles",
            "needs_confirmation": True,
            "missing": missing_kinds,
            "rejected": rejected,
            "error": (
                f"Could not match physically compatible {', '.join(missing_kinds)} profile(s) for "
                f"'{profile.name}' ({nozzle_str} mm nozzle, material '{f_req or 'unset'}').{rej_summary} "
                "If your physical nozzle changed, run `u1 profile set --nozzle <mm>` first."
            ),
            "hint": "Check `u1 profiles list` and specify compatible --machine, --process and --filament.",
        }

    out_dir = base / "profiles" / "local"
    out_dir = out_dir / "printers" / profile.key if profile.key else out_dir / _slugify(profile.id)
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging_dir = Path(tempfile.mkdtemp(prefix=f".sync-staging-{out_dir.name}-", dir=str(out_dir.parent)))

    managed_files = ("machine.json", "process.json", "filament_default.json", "manifest.json")
    results: dict[str, Any] = {}
    errors: list[str] = []
    warnings: list[str] = []

    try:
        # Phase 1: Flatten all 3 profiles into isolated staging directory (live files untouched).
        staged_payloads: dict[str, dict[str, Any]] = {}
        for label, src_path, filename in (
            ("machine", m_src, "machine.json"),
            ("process", p_src, "process.json"),
            ("filament", f_src, "filament_default.json"),
        ):
            res = flatten_to_file(src_path, staging_dir / filename, dirs, fix_zero_density=fix_zero_density)
            results[label] = res
            if not res.get("ok"):
                errors.append(f"{label}: {res.get('error')}")
                continue
            warnings.extend(res.get("warnings") or [])
            try:
                flat_data = json.loads((staging_dir / filename).read_text(encoding="utf-8"))
                staged_payloads[label] = flat_data
            except Exception as exc:
                errors.append(f"{label}: invalid flattened JSON ({exc})")

        # Phase 2: Post-inheritance physical validation on all staged flattened files.
        if not errors:
            flat_machine_name = str(staged_payloads["machine"].get("name") or selected_machine_name or "")
            for label in ("machine", "process", "filament"):
                val_errors = _validate_flattened_profile(
                    staged_payloads[label],
                    label,
                    profile=profile,
                    machine_identity=machine_identity,
                    aliases=aliases,
                    selected_machine_name=flat_machine_name,
                )
                errors.extend(val_errors)

        if errors:
            return {
                "ok": False,
                "tool": "u1-profiles",
                "rolled_back": True,
                "output_dir": str(out_dir),
                "details": results,
                "warnings": warnings,
                "errors": errors,
                "error": "Profile sync aborted before commit; previous configuration preserved: " + "; ".join(errors),
                "hint": "Fix the failing profile or pass compatible --machine, --process and --filament.",
            }

        # Phase 3: Prepare final paths, staged manifest, and validated candidate profile copy.
        final_machine = str((out_dir / "machine.json").resolve())
        final_process = str((out_dir / "process.json").resolve())
        final_filament = str((out_dir / "filament_default.json").resolve())
        filaments_list = [final_filament]

        manifest = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "printer_id": profile.id,
            "printer_key": profile.key,
            "printer_name": profile.name,
            "nozzle_mm": profile.nozzle_mm,
            "source_dirs": [str(d) for d in dirs],
            "machine": final_machine,
            "process": final_process,
            "filaments": filaments_list,
        }
        (staging_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

        candidate_profile: PrinterProfile | None = None
        if save_to_profile:
            candidate_data = copy.deepcopy(profile.to_dict())
            candidate_data["slicer"]["machine_profile"] = final_machine
            candidate_data["slicer"]["process_profile"] = final_process
            candidate_data["slicer"]["filament_profiles"] = list(filaments_list)
            candidate_profile = PrinterProfile.from_dict(candidate_data)

        # Phase 4: Snapshot all live files before atomic commit so any commit error rolls back completely.
        out_dir_existed = out_dir.exists()
        live_backup: dict[Path, bytes | None] = {
            out_dir / fn: _snapshot_file(out_dir / fn) for fn in managed_files
        }
        if save_to_profile:
            active_p = profile_path(base)
            live_backup[active_p] = _snapshot_file(active_p)
            archived_p = active_p.parent / "printers" / (profile.key or "default") / "profile.json"
            live_backup[archived_p] = _snapshot_file(archived_p)
            index_p = active_p.parent / "printers" / "INDEX.md"
            live_backup[index_p] = _snapshot_file(index_p)
            if not profile.key:
                env_p = base / ".env"
                live_backup[env_p] = _snapshot_file(env_p)

        try:
            out_dir.mkdir(parents=True, exist_ok=True)
            for fn in managed_files:
                os.replace(staging_dir / fn, out_dir / fn)

            if save_to_profile and candidate_profile is not None:
                save_profile(candidate_profile, base)
                if not profile.key:
                    upsert_env(
                        base,
                        {
                            "U1_ORCA_MACHINE": final_machine,
                            "U1_ORCA_PROCESS": final_process,
                            "U1_ORCA_FILAMENT": final_filament,
                        },
                    )
        except Exception as exc:
            for path, old_bytes in live_backup.items():
                _restore_file(path, old_bytes)
            if not out_dir_existed and out_dir.is_dir():
                try:
                    if not any(out_dir.iterdir()):
                        out_dir.rmdir()
                except OSError:
                    pass
            return {
                "ok": False,
                "tool": "u1-profiles",
                "rolled_back": True,
                "output_dir": str(out_dir),
                "details": results,
                "warnings": warnings,
                "errors": [str(exc)],
                "error": f"Profile sync commit failed and was rolled back; previous configuration preserved: {exc}",
            }

        # Update in-memory profile & result output paths only after commit succeeds.
        if save_to_profile:
            profile.slicer["machine_profile"] = final_machine
            profile.slicer["process_profile"] = final_process
            profile.slicer["filament_profiles"] = list(filaments_list)

        results["machine"]["output"] = final_machine
        results["process"]["output"] = final_process
        results["filament"]["output"] = final_filament

        return {
            "ok": True,
            "tool": "u1-profiles",
            "output_dir": str(out_dir),
            "machine": final_machine,
            "process": final_process,
            "filaments": filaments_list,
            "details": results,
            "warnings": warnings,
            "errors": [],
            "hint": "Flattened profiles ready for headless `u1 slice`.",
        }
    finally:
        shutil.rmtree(staging_dir, ignore_errors=True)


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
