from __future__ import annotations

import os
import re
import shutil
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

_SECRET_EXACT_KEYS = frozenset({"PRINTER_API_KEY", "SNAPMAKER_U1_API_KEY", "FAL_KEY"})
_SECRET_SUFFIX_RE = re.compile(
    r"(?:^|_)(?:API_KEY|API_TOKEN|AUTH_TOKEN|ACCESS_TOKEN|SECRET|SECRET_KEY|PASSWORD|PASSWD|PRIVATE_KEY)$",
    re.IGNORECASE,
)


def is_sensitive_env_key(key: str) -> bool:
    """Return True for printer/cloud/API credential environment variables."""
    up = key.upper()
    if up in _SECRET_EXACT_KEYS or up.startswith("ANYPRINT_"):
        return True
    return bool(_SECRET_SUFFIX_RE.search(up))


def sanitized_subprocess_env(
    base: Mapping[str, str] | None = None,
    *,
    allow: Iterable[str] = (),
    strip_pythonpath: bool = False,
) -> dict[str, str]:
    """Return a subprocess environment with all unrelated credentials stripped."""
    source = os.environ if base is None else base
    allowed = {str(k).upper() for k in allow if str(k).strip()}
    out: dict[str, str] = {}
    for k, v in source.items():
        up = k.upper()
        if strip_pythonpath and up == "PYTHONPATH":
            continue
        if up not in allowed and is_sensitive_env_key(k):
            continue
        out[k] = v
    return out

REPO_MARKERS = ("pyproject.toml", "AGENTS.md")

SLICER_DISPLAY_NAMES = {
    "snapmaker-orca": "Snapmaker Orca",
    "orcaslicer": "OrcaSlicer",
    "bambu-studio": "Bambu Studio",
    "prusaslicer": "PrusaSlicer",
    "cura": "UltiMaker Cura",
}

CLI_SLICE_CAPABLE = {"snapmaker-orca", "orcaslicer", "bambu-studio"}


def repo_root(start: Path | None = None) -> Path:
    here = (start or Path.cwd()).resolve()
    for candidate in (here, *here.parents):
        if any((candidate / m).exists() for m in REPO_MARKERS):
            return candidate
    return here


def safe_int(value: str | int | None, default: int) -> int:
    if value is None:
        return default
    if isinstance(value, int):
        return value
    s = str(value).strip()
    if not s:
        return default
    try:
        return int(s)
    except ValueError:
        return default


def load_dotenv(root: Path | None = None) -> None:
    env_file = (root or repo_root()) / ".env"
    if not env_file.is_file():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        os.environ.setdefault(key, value)


def upsert_env_text(text: str, key: str, value: str) -> str:
    """Insert or update KEY=VALUE in .env text, uncommenting `# KEY=...` templates."""
    needs_quote = " " in value and not (value.startswith('"') and value.endswith('"'))
    formatted = f'{key}="{value}"' if needs_quote else f"{key}={value}"
    active_re = re.compile(rf"^\s*{re.escape(key)}\s*=")
    commented_re = re.compile(rf"^\s*#\s*{re.escape(key)}\s*=")

    lines = text.splitlines()
    for idx, raw in enumerate(lines):
        if active_re.match(raw):
            lines[idx] = formatted
            return "\n".join(lines) + "\n"
    for idx, raw in enumerate(lines):
        if commented_re.match(raw):
            lines[idx] = formatted
            return "\n".join(lines) + "\n"
    if lines and lines[-1].strip():
        lines.append(formatted)
    elif lines:
        lines[-1] = formatted
    else:
        lines = [formatted]
    return "\n".join(lines) + "\n"


def upsert_env(root: Path, updates: dict[str, str]) -> Path:
    env_path = root / ".env"
    example = root / ".env.example"
    if not env_path.exists() and example.exists():
        env_path.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
    if not env_path.exists():
        env_path.write_text("", encoding="utf-8")
    text = env_path.read_text(encoding="utf-8")
    for k, v in updates.items():
        text = upsert_env_text(text, k, v)
    env_path.write_text(text, encoding="utf-8")
    return env_path


def user_apps_dirs() -> list[Path]:
    """Per-user install locations (new AnyPrintAgent path + legacy AgentStampanteU1 fallback)."""
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return [base / "AnyPrintAgent" / "apps", base / "AgentStampanteU1" / "apps"]
    return [Path.home() / "Applications"]


def user_apps_dir() -> Path:
    """Primary per-user install location used by scripts/bootstrap.py (backward compatible)."""
    dirs = user_apps_dirs()
    if len(dirs) > 1 and not dirs[0].exists() and dirs[1].exists():
        return dirs[1]
    return dirs[0]


def which_openscad() -> Path | None:
    env = os.environ.get("OPENSCAD_PATH")
    if env:
        p = Path(env).expanduser()
        if p.is_file():
            return p
    found = shutil.which("openscad") or shutil.which("OpenSCAD") or shutil.which("openscad.exe")
    if found:
        return Path(found)
    home = Path.home()
    apps_list = user_apps_dirs()
    pf = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
    pf86 = Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
    candidates = [
        Path("/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD"),
        Path("/Applications/OpenSCAD-nightly.app/Contents/MacOS/OpenSCAD"),
        home / "Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD",
        home / "Applications/OpenSCAD-nightly.app/Contents/MacOS/OpenSCAD",
        *(a / "OpenSCAD.app" / "Contents" / "MacOS" / "OpenSCAD" for a in apps_list),
        *(a / "OpenSCAD" / "openscad.exe" for a in apps_list),
        pf / "OpenSCAD" / "openscad.exe",
        pf86 / "OpenSCAD" / "openscad.exe",
        Path("/usr/bin/openscad"),
        Path("/usr/local/bin/openscad"),
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    pattern = "**/openscad.exe" if os.name == "nt" else "**/OpenSCAD"
    for apps in apps_list:
        if apps.is_dir():
            for hit in sorted(apps.glob(pattern)):
                if hit.is_file():
                    return hit
    return None


def _slicer_profile_dirs(slicer_type: str, binary: Path | None) -> list[str]:
    dirs: list[Path] = []
    if binary is not None:
        if sys.platform == "darwin" and binary.parent.name == "MacOS":
            res = binary.parent.parent / "Resources" / "profiles"
            if res.is_dir():
                dirs.append(res)
        for cand in (
            binary.parent / "resources" / "profiles",
            binary.parent.parent / "resources" / "profiles",
            binary.parent.parent / "share" / "OrcaSlicer" / "resources" / "profiles",
        ):
            if cand.is_dir():
                dirs.append(cand)

    home = Path.home()
    appdata = Path(os.environ.get("APPDATA") or (home / "AppData" / "Roaming"))
    app_names = {
        "snapmaker-orca": ("Snapmaker_Orca", "Snapmaker Orca"),
        "orcaslicer": ("OrcaSlicer",),
        "bambu-studio": ("BambuStudio",),
        "prusaslicer": ("PrusaSlicer",),
        "cura": ("cura",),
    }.get(slicer_type, ())

    for app_name in app_names:
        if os.name == "nt":
            base = appdata / app_name
        elif sys.platform == "darwin":
            base = home / "Library" / "Application Support" / app_name
        else:
            base = home / ".config" / app_name
        for sub in (base / "system", base / "user", base / "profiles"):
            if sub.is_dir():
                dirs.append(sub)

    seen: set[str] = set()
    out: list[str] = []
    for d in dirs:
        s = str(d.resolve())
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _infer_slicer_type(path: Path) -> str:
    low = str(path).lower()
    if "snapmaker" in low:
        return "snapmaker-orca"
    if "orca" in low:
        return "orcaslicer"
    if "bambu" in low:
        return "bambu-studio"
    if "prusa" in low:
        return "prusaslicer"
    if "cura" in low:
        return "cura"
    return "orcaslicer"


def detect_slicers(*, use_env: bool = True) -> dict[str, dict[str, Any]]:
    """Return all slicers found on the host, keyed by slicer id."""
    home = Path.home()
    apps_list = user_apps_dirs()
    pf = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
    pf86 = Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
    local = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local"))

    specs: dict[str, tuple[tuple[str, ...], list[Path], tuple[str, ...]]] = {
        "snapmaker-orca": (
            ("Snapmaker_Orca", "snapmaker-orca", "Snapmaker_Orca.exe", "snapmaker-orca.exe"),
            [
                Path("/Applications/Snapmaker Orca.app/Contents/MacOS/Snapmaker_Orca"),
                home / "Applications/Snapmaker Orca.app/Contents/MacOS/Snapmaker_Orca",
                *(a / "Snapmaker Orca.app" / "Contents" / "MacOS" / "Snapmaker_Orca" for a in apps_list),
                pf / "Snapmaker_Orca" / "snapmaker-orca.exe",
                pf / "Snapmaker_Orca" / "Snapmaker_Orca.exe",
                pf / "Snapmaker Orca" / "Snapmaker_Orca.exe",
                pf / "Snapmaker Orca" / "snapmaker-orca.exe",
                local / "Programs" / "Snapmaker_Orca" / "snapmaker-orca.exe",
                local / "Programs" / "Snapmaker_Orca" / "Snapmaker_Orca.exe",
                local / "Programs" / "Snapmaker Orca" / "Snapmaker_Orca.exe",
                local / "Programs" / "Snapmaker Orca" / "snapmaker-orca.exe",
            ],
            ("Snapmaker_Orca.exe", "snapmaker-orca.exe"),
        ),
        "orcaslicer": (
            ("orca-slicer", "orcaslicer", "OrcaSlicer", "orca-slicer.exe", "OrcaSlicer.exe"),
            [
                Path("/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer"),
                home / "Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer",
                *(a / "OrcaSlicer.app" / "Contents" / "MacOS" / "OrcaSlicer" for a in apps_list),
                pf / "OrcaSlicer" / "orca-slicer.exe",
                pf / "OrcaSlicer" / "OrcaSlicer.exe",
                local / "Programs" / "OrcaSlicer" / "orca-slicer.exe",
            ],
            ("orca-slicer.exe", "OrcaSlicer.exe"),
        ),
        "bambu-studio": (
            ("bambu-studio", "BambuStudio", "bambu-studio.exe"),
            [
                Path("/Applications/BambuStudio.app/Contents/MacOS/BambuStudio"),
                home / "Applications/BambuStudio.app/Contents/MacOS/BambuStudio",
                pf / "Bambu Studio" / "bambu-studio.exe",
            ],
            ("bambu-studio.exe",),
        ),
        "prusaslicer": (
            ("prusa-slicer", "prusaslicer", "prusa-slicer-console.exe", "prusa-slicer.exe"),
            [
                Path("/Applications/Original Prusa Drivers/PrusaSlicer.app/Contents/MacOS/PrusaSlicer"),
                Path("/Applications/PrusaSlicer.app/Contents/MacOS/PrusaSlicer"),
                pf / "Prusa3D" / "PrusaSlicer" / "prusa-slicer-console.exe",
                pf / "Prusa3D" / "PrusaSlicer" / "prusa-slicer.exe",
                pf86 / "Prusa3D" / "PrusaSlicer" / "prusa-slicer.exe",
            ],
            ("prusa-slicer-console.exe", "prusa-slicer.exe"),
        ),
        "cura": (
            ("cura", "UltiMaker-Cura", "UltiMaker-Cura.exe", "Cura.exe"),
            [
                Path("/Applications/UltiMaker Cura.app/Contents/MacOS/UltiMaker-Cura"),
                pf / "UltiMaker Cura" / "UltiMaker-Cura.exe",
            ],
            ("UltiMaker-Cura.exe", "Cura.exe"),
        ),
    }

    found: dict[str, Path] = {}
    if use_env:
        for env_key in ("SLICER_BIN", "ORCA_SLICER_BIN"):
            env_val = os.environ.get(env_key, "").strip()
            if env_val:
                p = Path(env_val).expanduser()
                if p.is_file():
                    found.setdefault(_infer_slicer_type(p), p)

    for slicer_id, (which_names, candidates, win_globs) in specs.items():
        if slicer_id in found:
            continue
        for name in which_names:
            w = shutil.which(name)
            if w:
                found[slicer_id] = Path(w)
                break
        if slicer_id in found:
            continue
        for cand in candidates:
            if cand.is_file():
                found[slicer_id] = cand
                break
        if slicer_id not in found and os.name == "nt":
            for apps in apps_list:
                if not apps.is_dir():
                    continue
                for gname in win_globs:
                    hits = sorted(apps.glob(f"**/{gname}"))
                    if hits:
                        found[slicer_id] = hits[0]
                        break
                if slicer_id in found:
                    break

    result: dict[str, dict[str, Any]] = {}
    for slicer_id, path in found.items():
        result[slicer_id] = {
            "type": slicer_id,
            "name": SLICER_DISPLAY_NAMES.get(slicer_id, slicer_id),
            "path": str(path),
            "cli_slice_capable": slicer_id in CLI_SLICE_CAPABLE,
            "profile_dirs": _slicer_profile_dirs(slicer_id, path),
        }
    return result


def detect_slicers_for_profile(profile_key: str = "", *, detector: Any = None) -> dict[str, dict[str, Any]]:
    """Call detect_slicers isolating named printers from legacy SLICER_BIN/ORCA_SLICER_BIN env vars."""
    fn = detect_slicers if detector is None else detector
    if not profile_key:
        return fn()
    try:
        return fn(use_env=False)
    except TypeError:
        return fn()


def which_slicer(
    preferred_type: str | None = None,
    configured_bin: str | None = None,
    *,
    cli_only: bool = False,
    strict: bool = False,
    use_env: bool | None = None,
) -> tuple[str | None, Path | None]:
    """Resolve the best matching slicer binary (respecting explicit config first)."""
    if preferred_type == "none":
        return None, None
    if configured_bin:
        p = Path(configured_bin).expanduser()
        if p.is_file():
            stype = preferred_type or _infer_slicer_type(p)
            if not cli_only or stype in CLI_SLICE_CAPABLE:
                return stype, p

    allow_env = (not strict) if use_env is None else use_env
    detected = detect_slicers_for_profile("" if allow_env else "strict")
    if preferred_type and preferred_type in detected:
        info = detected[preferred_type]
        if not cli_only or info["cli_slice_capable"]:
            return preferred_type, Path(info["path"])

    if strict:
        return None, None
    priority = ("snapmaker-orca", "orcaslicer", "bambu-studio", "prusaslicer", "cura")
    for stype in priority:
        if stype in detected:
            info = detected[stype]
            if not cli_only or info["cli_slice_capable"]:
                return stype, Path(info["path"])
    return None, None


def which_orca() -> Path | None:
    """Backward-compatible helper returning Snapmaker Orca or OrcaSlicer binary."""
    env = os.environ.get("ORCA_SLICER_BIN", "").strip()
    if env:
        p = Path(env).expanduser()
        if p.is_file():
            return p
    detected = detect_slicers()
    for stype in ("snapmaker-orca", "orcaslicer"):
        if stype in detected:
            return Path(detected[stype]["path"])
    return None
