from __future__ import annotations

import argparse
import copy
import json
import math
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from u1tools.iojson import emit
from u1tools.paths import load_dotenv, repo_root, safe_int

PROFILE_REL_PATH = Path(".u1") / "profile.json"
VALID_BACKENDS = ("none", "moonraker-u1", "moonraker-generic")
VALID_SLICERS = ("snapmaker-orca", "orcaslicer", "bambu-studio", "prusaslicer", "cura", "none")


def printer_key(value: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", value) or re.fullmatch(
        r"con|prn|aux|nul|com[0-9]|lpt[0-9]", value
    ):
        raise ValueError("Use a short lowercase printer key (e.g. lab-left).")
    return value


def clean_materials(raw: list[Any] | None) -> list[str]:
    if raw is None:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        val = str(item).strip()
        if not val:
            raise ValueError("Material names cannot be empty.")
        key = val.upper()
        if key not in seen:
            seen.add(key)
            out.append(val)
    return out


def default_tool_labels(extruders: int, *, vendor: str = "generic") -> list[dict[str, str]]:
    labels: list[dict[str, str]] = []
    for i in range(max(1, extruders)):
        if vendor == "snapmaker":
            display = f"Toolhead {i + 1}"
        elif vendor == "bambu" and extruders > 1:
            display = f"AMS Slot {i + 1}"
        else:
            display = f"Estrusore {i + 1}"
        klipper = "extruder" if i == 0 else f"extruder{i}"
        labels.append({"tool": f"T{i}", "display": display, "klipper": klipper})
    return labels


@dataclass
class PrinterProfile:
    schema_version: int = 1
    id: str = "snapmaker-u1"
    name: str = "Snapmaker U1"
    vendor: str = "snapmaker"
    kinematics: str = "corexy-toolchanger"
    bed_mm: list[float] = field(default_factory=lambda: [270.0, 270.0, 270.0])
    safe_bed_mm: list[float] = field(default_factory=lambda: [250.0, 250.0, 250.0])
    extruders: int = 4
    tool_labels: list[dict[str, str]] = field(default_factory=lambda: default_tool_labels(4, vendor="snapmaker"))
    nozzle_mm: float = 0.4
    min_wall_mm: float = 0.8
    overhang_deg: float = 45.0
    max_nozzle_temp: int = 300
    max_bed_temp: int = 100
    materials: list[str] = field(default_factory=lambda: ["PLA", "PETG", "TPU", "PVA"])
    gcode_flavor: str = "klipper"
    required_start_macros: list[str] = field(default_factory=lambda: ["PRINT_START"])
    expected_printer_id_contains: str = "Snapmaker U1"
    slicer: dict[str, Any] = field(
        default_factory=lambda: {
            "type": "snapmaker-orca",
            "bin": "",
            "machine_profile": "",
            "process_profile": "",
            "filament_profiles": [],
        }
    )
    backend: dict[str, Any] = field(
        default_factory=lambda: {
            "type": "moonraker-u1",
            "host": "",
            "port": 7125,
            "api_key_env": "SNAPMAKER_U1_API_KEY",
            "camera_snapshot_url": "",
            "camera_max_age_seconds": 60,
        }
    )
    autonomy_level: int = 0
    docs: str = "printers/snapmaker_u1.md"
    # Empty on legacy single-printer installations. The preset id is not a machine identity.
    key: str = ""

    def slicer_env(self, name: str) -> str:
        return "" if self.key else os.environ.get(name, "").strip()

    def valid_tools(self) -> tuple[str, ...]:
        return tuple(f"T{i}" for i in range(max(1, int(self.extruders))))

    def tool_info(self, tool: str) -> dict[str, str]:
        t = tool.upper()
        for entry in self.tool_labels:
            if str(entry.get("tool", "")).upper() == t:
                return entry
        idx = int(t[1:]) if t.startswith("T") and t[1:].isdigit() else 0
        return {
            "tool": t,
            "display": f"Toolhead {idx + 1}" if self.vendor == "snapmaker" else f"Estrusore {idx + 1}",
            "klipper": "extruder" if idx == 0 else f"extruder{idx}",
        }

    def effective_host(self) -> str:
        host = str(self.backend.get("host") or "").strip()
        if host or self.key:
            return host
        return (os.environ.get("PRINTER_HOST") or os.environ.get("SNAPMAKER_U1_HOST") or "").strip()

    def effective_port(self) -> int:
        env_port = os.environ.get("PRINTER_PORT") or os.environ.get("SNAPMAKER_U1_PORT")
        if not self.key and env_port and env_port.strip():
            return safe_int(env_port, 7125)
        return safe_int(self.backend.get("port"), 7125)

    def effective_api_key(self) -> str:
        if self.key:
            return os.environ.get(self.backend["api_key_env"], "").strip()
        key_env = str(self.backend.get("api_key_env") or "PRINTER_API_KEY").strip()
        for name in (key_env, "PRINTER_API_KEY", "SNAPMAKER_U1_API_KEY"):
            val = os.environ.get(name, "").strip()
            if val:
                return val
        return ""

    def effective_camera_url(self) -> str:
        url = str(self.backend.get("camera_snapshot_url") or "").strip()
        if url or self.key:
            return url
        return os.environ.get("PRINTER_CAMERA_URL", "").strip()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "key": self.key,
            "id": self.id,
            "name": self.name,
            "vendor": self.vendor,
            "kinematics": self.kinematics,
            "bed_mm": [float(x) for x in self.bed_mm],
            "safe_bed_mm": [float(x) for x in self.safe_bed_mm],
            "extruders": int(self.extruders),
            "tool_labels": copy.deepcopy(self.tool_labels),
            "nozzle_mm": float(self.nozzle_mm),
            "min_wall_mm": float(self.min_wall_mm),
            "overhang_deg": float(self.overhang_deg),
            "max_nozzle_temp": int(self.max_nozzle_temp),
            "max_bed_temp": int(self.max_bed_temp),
            "materials": list(self.materials),
            "gcode_flavor": self.gcode_flavor,
            "required_start_macros": list(self.required_start_macros),
            "expected_printer_id_contains": self.expected_printer_id_contains,
            "slicer": copy.deepcopy(self.slicer),
            "backend": copy.deepcopy(self.backend),
            "autonomy_level": int(self.autonomy_level),
            "docs": self.docs,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PrinterProfile:
        base = cls()
        raw = dict(data)
        key = printer_key(raw["key"]) if raw.get("key") else ""
        if "name" in raw and not str(raw["name"] or "").strip():
            raise ValueError("Printer name cannot be empty.")
        if "extruders" in raw and raw["extruders"] is not None:
            raw_ext = safe_int(raw["extruders"], -1)
            if raw_ext < 1:
                raise ValueError("extruders must be >= 1.")
            extruders = raw_ext
        else:
            extruders = base.extruders
        vendor = str(raw.get("vendor") or base.vendor)
        nozzle = float(raw.get("nozzle_mm", base.nozzle_mm))
        min_wall = float(raw.get("min_wall_mm", round(nozzle * 2.0, 3)))
        overhang_deg = float(raw.get("overhang_deg", base.overhang_deg))
        if not (math.isfinite(overhang_deg) and 0 < overhang_deg < 90):
            raise ValueError("overhang_deg must be between 0 and 90 degrees.")
        max_nozzle_temp = safe_int(raw.get("max_nozzle_temp"), base.max_nozzle_temp)
        max_bed_temp = safe_int(raw.get("max_bed_temp"), base.max_bed_temp)
        if max_nozzle_temp <= 0 or max_bed_temp < 0:
            raise ValueError("Temperature limits must be positive (max_bed_temp >= 0).")

        bed = [float(x) for x in (raw.get("bed_mm") or base.bed_mm)]
        if len(bed) != 3:
            raise ValueError("bed_mm must have exactly 3 numeric values [X, Y, Z]")
        safe_bed = [float(x) for x in (raw.get("safe_bed_mm") or [max(10.0, b - 15.0) for b in bed])]
        if len(safe_bed) != 3:
            raise ValueError("safe_bed_mm must have exactly 3 numeric values [X, Y, Z]")
        if any(not math.isfinite(v) or v <= 0 for v in [*bed, *safe_bed, nozzle, min_wall]):
            raise ValueError("Bed, nozzle and min_wall dimensions must be finite and positive.")
        if any(s > b for s, b in zip(safe_bed, bed)):
            raise ValueError("Safe volume exceeds the build volume.")

        raw_materials = raw.get("materials")
        if raw_materials is not None:
            if not isinstance(raw_materials, list) or not raw_materials:
                raise ValueError("materials must be a non-empty list.")
            materials = clean_materials(raw_materials)
        else:
            materials = list(base.materials)

        tool_labels = raw.get("tool_labels")
        if not isinstance(tool_labels, list) or len(tool_labels) < extruders:
            tool_labels = default_tool_labels(extruders, vendor=vendor)

        slicer = copy.deepcopy(base.slicer)
        if isinstance(raw.get("slicer"), dict):
            slicer.update(raw["slicer"])
        stype = str(slicer.get("type") or "none").strip()
        if stype not in VALID_SLICERS:
            raise ValueError(f"unsupported slicer.type '{stype}'; expected one of {VALID_SLICERS}")
        slicer["type"] = stype
        if not isinstance(slicer.get("filament_profiles"), list):
            slicer["filament_profiles"] = []

        backend = copy.deepcopy(base.backend)
        if isinstance(raw.get("backend"), dict):
            backend.update(raw["backend"])
        port = safe_int(backend.get("port"), 7125)
        if not (1 <= port <= 65535):
            raise ValueError(f"backend.port must be in 1..65535; got {port}")
        backend["port"] = port
        backend["camera_max_age_seconds"] = safe_int(backend.get("camera_max_age_seconds"), 60)
        btype = str(backend.get("type") or "none").strip()
        if btype not in VALID_BACKENDS:
            raise ValueError(f"unsupported backend.type '{btype}'; expected one of {VALID_BACKENDS}")
        backend["type"] = btype
        if key:
            backend["api_key_env"] = "ANYPRINT_" + key.upper().replace("-", "_") + "_API_KEY"

        autonomy = safe_int(raw.get("autonomy_level"), 0)
        if autonomy not in (0, 1, 2):
            raise ValueError(f"autonomy_level must be 0, 1, or 2; got {autonomy}")

        return cls(
            key=key,
            schema_version=safe_int(raw.get("schema_version"), 1),
            id=str(raw.get("id") or base.id),
            name=str(raw.get("name") or base.name).strip(),
            vendor=vendor,
            kinematics=str(raw.get("kinematics") or base.kinematics),
            bed_mm=bed,
            safe_bed_mm=safe_bed,
            extruders=extruders,
            tool_labels=tool_labels,
            nozzle_mm=nozzle,
            min_wall_mm=min_wall,
            overhang_deg=overhang_deg,
            max_nozzle_temp=max_nozzle_temp,
            max_bed_temp=max_bed_temp,
            materials=materials,
            gcode_flavor=str(raw.get("gcode_flavor", "")),
            required_start_macros=[str(m) for m in (raw.get("required_start_macros") or [])],
            expected_printer_id_contains=str(raw.get("expected_printer_id_contains", "")),
            slicer=slicer,
            backend=backend,
            autonomy_level=autonomy,
            docs=str(raw.get("docs") or ""),
        )


def profile_path(root: Path | None = None) -> Path:
    override = os.environ.get("U1_PROFILE_PATH", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return (root or repo_root()) / PROFILE_REL_PATH


def presets_dir(root: Path | None = None) -> Path:
    return (root or repo_root()) / "printers"


def is_profile_configured(root: Path | None = None) -> bool:
    return profile_path(root).is_file()


def list_presets(root: Path | None = None) -> list[dict[str, Any]]:
    pdir = presets_dir(root)
    if not pdir.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for f in sorted(pdir.glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            prof = PrinterProfile.from_dict(data)
            out.append(
                {
                    "id": prof.id,
                    "name": prof.name,
                    "vendor": prof.vendor,
                    "bed_mm": prof.bed_mm,
                    "extruders": prof.extruders,
                    "nozzle_mm": prof.nozzle_mm,
                    "slicer": prof.slicer.get("type"),
                    "backend": prof.backend.get("type"),
                    "file": str(f),
                }
            )
        except Exception:
            continue
    return out


def load_preset(preset_id: str, root: Path | None = None) -> PrinterProfile:
    pdir = presets_dir(root)
    slug = preset_id.strip().lower().replace("_", "-")
    for f in sorted(pdir.glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        file_slug = f.stem.lower().replace("_", "-")
        data_id = str(data.get("id", "")).lower().replace("_", "-")
        if slug in {file_slug, data_id}:
            return PrinterProfile.from_dict(data)
    available = [p["id"] for p in list_presets(root)]
    raise FileNotFoundError(f"Unknown printer preset '{preset_id}'. Available: {', '.join(available)}")


def load_profile(root: Path | None = None, *, explicit_path: Path | None = None) -> tuple[PrinterProfile, bool, Path]:
    """Return (profile, configured_on_disk, path).

    Falls back to the Snapmaker U1 preset if `.u1/profile.json` has not been created yet,
    so existing workflows continue to work while signaling `configured=False` to discovery.
    """
    base = root or repo_root()
    p = explicit_path.resolve() if explicit_path else profile_path(base)
    if p.is_file():
        data = json.loads(p.read_text(encoding="utf-8"))
        return PrinterProfile.from_dict(data), True, p
    u1_preset = presets_dir(base) / "snapmaker_u1.json"
    if u1_preset.is_file():
        data = json.loads(u1_preset.read_text(encoding="utf-8"))
        return PrinterProfile.from_dict(data), False, p
    return PrinterProfile(), False, p


def _write(p: Path, content: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    pending: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=p.parent, delete=False, mode="w", encoding="utf-8") as f:
            pending = Path(f.name)
            f.write(content)
        pending.replace(p)
        pending = None
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


def _read_saved(folder: Path) -> PrinterProfile:
    key = printer_key(folder.name)
    data = json.loads((folder / "profile.json").read_text(encoding="utf-8"))
    required = {"id", "name", "bed_mm", "nozzle_mm", "slicer", "backend", "autonomy_level"}
    if not isinstance(data, dict) or not required.issubset(data) or (data.get("key") or "default") != key:
        raise ValueError(f"Invalid printer record for {key}")
    return PrinterProfile.from_dict(data)


def _render_index(folder: Path, listing: dict[str, Any]) -> None:
    lines = ["# AnyPrint Agent", "", f"Active: {listing['active'] or 'none'}", ""]
    for item in listing["printers"]:
        key = item["key"]
        notes = Path(item["notes"])
        if not notes.exists():
            _write(
                notes,
                "# Printer notes\n\n## Model and hardware\n\n## Official sources and dates\n\n"
                "## Slicer and materials\n\n## Print results\n\n## Open questions\n",
            )
        name = " ".join(item["name"].split())
        lines.append(f"- [{key}]({key}/notes.md) · {name} · {item['nozzle_mm']:g} mm · {item['slicer']}")
    _write(folder / "INDEX.md", "\n".join(lines) + "\n")


def inventory(root: Path) -> dict[str, Any]:
    active, configured, path = load_profile(root)
    folder = path.parent / "printers"
    current = (active.key or "default") if configured else None
    profiles: dict[str, PrinterProfile] = {current: active} if current else {}
    invalid_entries: list[dict[str, str]] = []
    if folder.is_dir():
        for saved in sorted(folder.glob("*/profile.json")):
            if saved.parent.name == current:
                continue
            try:
                profiles[saved.parent.name] = _read_saved(saved.parent)
            except (ValueError, OSError, TypeError) as exc:
                invalid_entries.append({"folder": saved.parent.name, "path": str(saved), "error": str(exc)})
    index_path = folder / "INDEX.md"
    result: dict[str, Any] = {
        "active": current,
        "index": str(index_path),
        "index_exists": index_path.is_file(),
        "printers": [
            {
                "key": key,
                "name": item.name,
                "preset": item.id,
                "slicer": item.slicer["type"],
                "nozzle_mm": item.nozzle_mm,
                "materials": item.materials,
                "notes": str(folder / key / "notes.md"),
                "notes_exists": (folder / key / "notes.md").is_file(),
                "profile_path": str(folder / key / "profile.json"),
            }
            for key, item in profiles.items()
        ],
    }
    if invalid_entries:
        result["invalid_entries"] = invalid_entries
    return result


def save_profile(profile: PrinterProfile, root: Path | None = None, *, explicit_path: Path | None = None) -> Path:
    validated = PrinterProfile.from_dict(profile.to_dict())
    base = root or repo_root()
    p = explicit_path.resolve() if explicit_path else profile_path(base)
    data = json.dumps(validated.to_dict(), indent=2, ensure_ascii=False) + "\n"
    if explicit_path:
        _write(p, data)
        return p
    folder = p.parent / "printers"
    target_key = validated.key or "default"
    previous_payload: tuple[str, str] | None = None
    if p.is_file():
        try:
            previous, _, _ = load_profile(base)
            prev_key = previous.key or "default"
            if prev_key != target_key:
                # Archive the latest active file, including edits made outside this CLI.
                previous_payload = (prev_key, p.read_text(encoding="utf-8"))
        except (ValueError, OSError, TypeError):
            # Do not fail saving a valid new profile if the previous active file was manually corrupted.
            previous_payload = None
    if previous_payload is not None:
        _write(folder / previous_payload[0] / "profile.json", previous_payload[1])
    # Always keep the per-printer copy synchronized with .u1/profile.json.
    _write(folder / target_key / "profile.json", data)
    _write(p, data)
    listing = inventory(base)
    _render_index(folder, listing)
    return p


def remove_profile(key: str, root: Path | None = None) -> dict[str, Any]:
    clean_key = printer_key(key)
    base = root or repo_root()
    active, configured, ppath = load_profile(base)
    active_key = (active.key or "default") if configured else None
    if clean_key == active_key:
        raise ValueError(f"Cannot remove active printer '{clean_key}'. Switch first with `u1 profile use <OTHER>`.")
    folder = ppath.parent / "printers"
    target_dir = folder / clean_key
    if not target_dir.is_dir() or not (target_dir / "profile.json").is_file():
        raise FileNotFoundError(f"Saved printer '{clean_key}' not found.")
    shutil.rmtree(target_dir)
    listing = inventory(base)
    _render_index(folder, listing)
    return {"removed": clean_key, **listing}


def parse_vec3(raw: str) -> list[float]:
    parts = [x.strip() for x in raw.replace("x", ",").replace("X", ",").split(",") if x.strip()]
    if len(parts) != 3:
        raise ValueError(f"expected 3 dimensions like '220,220,250' or '220x220x250', got '{raw}'")
    vals = [float(x) for x in parts]
    if any(v <= 0 for v in vals):
        raise ValueError("bed dimensions must be positive numbers in mm")
    return vals


def main(argv: list[str] | None = None) -> int:
    root = repo_root()
    load_dotenv(root)
    p = argparse.ArgumentParser(prog="u1 profile")
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("show", help="show active printer profile")
    sub.add_parser("list", help="list saved printers and their private notes")
    sub.add_parser("use", help="activate a saved printer").add_argument("key")
    sub.add_parser("remove", help="remove a non-active saved printer").add_argument("key")
    sub.add_parser("list-presets", help="list built-in printer presets")

    s = sub.add_parser("set", help="update fields on the active printer profile")
    s.add_argument("--name", default=None)
    s.add_argument("--material", action="append", help="replace material list (repeatable)")
    s.add_argument("--bed", default=None, help="X,Y,Z in mm (e.g. 220,220,250)")
    s.add_argument("--safe-bed", default=None, help="X,Y,Z safe box in mm")
    s.add_argument("--extruders", type=int, default=None)
    s.add_argument("--nozzle", type=float, default=None)
    s.add_argument("--max-nozzle-temp", type=int, default=None)
    s.add_argument("--max-bed-temp", type=int, default=None)
    s.add_argument("--slicer", choices=VALID_SLICERS, default=None)
    s.add_argument("--slicer-bin", default=None)
    s.add_argument("--backend", choices=VALID_BACKENDS, default=None)
    s.add_argument("--host", default=None)
    s.add_argument("--port", type=int, default=None)
    s.add_argument("--camera-url", default=None)
    s.add_argument("--autonomy", type=int, choices=(0, 1, 2), default=None)

    args = p.parse_args(argv)
    if args.action == "list-presets":
        return emit({"ok": True, "tool": "u1-profile", "presets": list_presets(root)})

    try:
        if args.action == "list":
            return emit({"ok": True, "tool": "u1-profile", **inventory(root)})
        profile, configured, ppath = load_profile(root)
        if args.action == "use":
            key = printer_key(args.key)
            prev_key = (profile.key or "default") if configured else None
            if not configured or key != prev_key:
                profile = _read_saved(ppath.parent / "printers" / key)
            save_profile(profile, root)
            switched = prev_key is not None and prev_key != key
            payload = {"ok": True, "tool": "u1-profile", **inventory(root)}
            if switched:
                payload["switched_from"] = prev_key
                payload["invalidated"] = ["dfam", "preview", "slice", "gcode", "preflight", "print_approval"]
                payload["hint"] = (
                    f"Switched active printer from '{prev_key}' to '{key}'. Read its notes and re-run "
                    "u1 doctor, u1 route, DfAM, slicing and preflight for the new target."
                )
            return emit(payload)
        if args.action == "remove":
            return emit({"ok": True, "tool": "u1-profile", **remove_profile(args.key, root)})
        if args.action == "set" and not configured:
            raise ValueError("Choose a printer with u1 init --preset ID --key KEY first.")
    except (ValueError, OSError, TypeError) as exc:
        return emit({"ok": False, "tool": "u1-profile", "error": str(exc)})
    if args.action == "show":
        active_key = (profile.key or "default") if configured else None
        notes_path = (ppath.parent / "printers" / active_key / "notes.md") if active_key else None
        return emit(
            {
                "ok": True,
                "tool": "u1-profile",
                "configured": configured,
                "key": active_key,
                "path": str(ppath),
                "notes": str(notes_path) if notes_path else None,
                "notes_exists": bool(notes_path and notes_path.is_file()),
                "profile": profile.to_dict(),
                "effective": {
                    "host": profile.effective_host() or None,
                    "port": profile.effective_port(),
                    "camera_url": profile.effective_camera_url() or None,
                    "api_key_env": profile.backend.get("api_key_env"),
                    "api_key_configured": bool(profile.effective_api_key()),
                },
            }
        )

    try:
        if args.material is not None:
            profile.materials = clean_materials(args.material)
        if args.name is not None:
            if not args.name.strip():
                raise ValueError("Printer name cannot be empty.")
            profile.name = args.name.strip()
        if args.bed is not None:
            profile.bed_mm = parse_vec3(args.bed)
            if args.safe_bed is None:
                profile.safe_bed_mm = [max(10.0, b - 15.0) for b in profile.bed_mm]
        if args.safe_bed is not None:
            profile.safe_bed_mm = parse_vec3(args.safe_bed)
        if args.extruders is not None:
            if args.extruders < 1:
                raise ValueError("extruders must be >= 1.")
            profile.extruders = args.extruders
            profile.tool_labels = default_tool_labels(profile.extruders, vendor=profile.vendor)
        if args.nozzle is not None:
            profile.nozzle_mm = float(args.nozzle)
            profile.min_wall_mm = round(profile.nozzle_mm * 2.0, 3)
        if args.max_nozzle_temp is not None:
            profile.max_nozzle_temp = args.max_nozzle_temp
        if args.max_bed_temp is not None:
            profile.max_bed_temp = args.max_bed_temp
        if (args.slicer and args.slicer != profile.slicer["type"]) or (profile.key and (
            args.nozzle is not None or args.material is not None or args.bed is not None
            or args.extruders is not None or args.slicer_bin is not None
            or args.max_nozzle_temp is not None or args.max_bed_temp is not None
        )):
            profile.slicer.update(machine_profile="", process_profile="", filament_profiles=[])
        if args.slicer is not None and args.slicer != profile.slicer["type"]:
            profile.slicer["bin"] = ""
            profile.slicer["type"] = args.slicer
        if args.slicer_bin is not None:
            profile.slicer["bin"] = args.slicer_bin
        if args.backend is not None:
            profile.backend["type"] = args.backend
        if args.host is not None:
            profile.backend["host"] = args.host.strip()
        if args.port is not None:
            profile.backend["port"] = args.port
        if args.camera_url is not None:
            profile.backend["camera_snapshot_url"] = args.camera_url.strip()
        if args.autonomy is not None:
            profile.autonomy_level = args.autonomy
        if profile.autonomy_level and profile.backend["type"] == "none":
            raise ValueError("LAN control requires a configured network backend.")
        validated = PrinterProfile.from_dict(profile.to_dict())
    except Exception as exc:
        return emit({"ok": False, "tool": "u1-profile", "error": str(exc)})

    saved = save_profile(validated, root)
    return emit(
        {
            "ok": True,
            "tool": "u1-profile",
            "path": str(saved),
            "profile": validated.to_dict(),
        }
    )
