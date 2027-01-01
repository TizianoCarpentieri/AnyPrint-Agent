from __future__ import annotations

import argparse
import math
import re
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import find_objects, label, maximum_filter

from u1tools.gcode_check import extract_gcode_from_3mf, validate_gcode_text
from u1tools.iojson import emit
from u1tools.paths import load_dotenv, repo_root
from u1tools.profile import PrinterProfile, load_profile

_MOVE_RE = re.compile(r"^\s*G0*[0123]\b(.*)$", re.IGNORECASE)
_AXIS_RE = re.compile(r"\b([XYZEF])\s*([-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+))", re.IGNORECASE)
_TOOL_RE = re.compile(r"^\s*T(\d+)\b", re.IGNORECASE)
_FAN_RE = re.compile(r"^\s*M106\b(.*)$", re.IGNORECASE)
_FAN_OFF_RE = re.compile(r"^\s*M107\b(.*)$", re.IGNORECASE)
_FAN_PARAM_RE = re.compile(r"\b([PS])\s*([0-9]+(?:\.[0-9]+)?)", re.IGNORECASE)
_LOG_CRITICAL_PATTERNS = (
    ("lost_branch", re.compile(r"potentially\s+lost\s+branch", re.IGNORECASE)),
    ("path_conflict", re.compile(r"conflit|conflict|collision", re.IGNORECASE)),
    ("floating_warning", re.compile(r"floating\s+(?:cantilever|region|island|part)", re.IGNORECASE)),
    ("empty_layer_warning", re.compile(r"empty\s+layer", re.IGNORECASE)),
)
_TOOL_PALETTE = (
    (36, 40, 48),
    (194, 146, 98),
    (102, 70, 52),
    (0, 210, 255),
    (230, 92, 92),
    (98, 196, 128),
    (216, 180, 72),
    (176, 120, 224),
)


def inspect_project_3mf(path: Path) -> dict[str, Any]:
    """Inspect a .3mf archive for multi-object overlaps, painted facets, and embedded project configs."""
    path = path.resolve()
    if not path.is_file():
        return {"ok": False, "error": f"3MF not found: {path}"}
    try:
        with zipfile.ZipFile(path, "r") as z:
            names = set(z.namelist())
            model_members = sorted(
                n for n in names if n.lower().endswith(".model") and n.lower().startswith("3d/")
            )
            objects = 0
            build_items = 0
            paint_color_tris = 0
            paint_seam_tris = 0
            paint_supports_tris = 0
            for member in model_members:
                xml_txt = z.read(member).decode("utf-8", errors="replace")
                objects += len(re.findall(r"<object\b", xml_txt))
                build_items += len(re.findall(r"<item\b", xml_txt))
                paint_color_tris += len(re.findall(r'paint_color="', xml_txt))
                paint_seam_tris += len(re.findall(r'paint_seam="', xml_txt))
                paint_supports_tris += len(re.findall(r'paint_supports="', xml_txt))
            has_project_settings = "Metadata/project_settings.config" in names
            has_vlh_profile = "Metadata/layer_heights_profile.txt" in names
            has_model_settings = "Metadata/model_settings.config" in names
    except zipfile.BadZipFile:
        return {"ok": False, "error": f"invalid 3MF zip archive: {path}"}

    warnings: list[str] = []
    if build_items > 1:
        warnings.append(
            f"3MF contains {build_items} build items ({objects} object definitions); verify they do not overlap on the plate."
        )
    return {
        "ok": True,
        "path": str(path),
        "model_members": model_members,
        "objects": objects,
        "build_items": build_items,
        "paint_color_triangles": paint_color_tris,
        "paint_seam_triangles": paint_seam_tris,
        "paint_supports_triangles": paint_supports_tris,
        "has_project_settings": has_project_settings,
        "has_model_settings": has_model_settings,
        "has_vlh_profile": has_vlh_profile,
        "warnings": warnings,
    }


def _scan_slicer_log(log_text: str) -> list[dict[str, str]]:
    hits: list[dict[str, str]] = []
    for raw in log_text.splitlines():
        line = raw.strip()
        if not line or "exclude_triangles" in line.lower():
            continue
        for code, pat in _LOG_CRITICAL_PATTERNS:
            if pat.search(line):
                hits.append({"code": code, "line": line[:240]})
                break
    return hits


def _classify_feature(cur_type: str) -> str:
    low = cur_type.lower()
    if "prime tower" in low or "wipe tower" in low:
        return "tower"
    if "support" in low:
        if "interface" in low:
            return "support_interface"
        return "support"
    if "brim" in low or "skirt" in low:
        return "brim"
    if low == "custom":
        return "custom"
    return "model"


def _parse_comment_floats(text: str, key: str) -> list[float]:
    m = re.search(rf"^\s*;\s*{re.escape(key)}\s*=\s*(.+)$", text, re.IGNORECASE | re.MULTILINE)
    if not m:
        return []
    out: list[float] = []
    for tok in re.split(r"[;,\s]+", m.group(1).strip()):
        try:
            out.append(float(tok))
        except ValueError:
            continue
    return out


def _rasterize(
    segs: list[tuple[float, float, float, float]],
    *,
    ox: float,
    oy: float,
    res: float,
    nx: int,
    ny: int,
) -> np.ndarray:
    grid = np.zeros((ny, nx), dtype=bool)
    if not segs:
        return grid
    arr = np.asarray(segs, dtype=np.float64)
    x0, y0, x1, y1 = arr[:, 0], arr[:, 1], arr[:, 2], arr[:, 3]
    inv = 1.0 / res
    # Plot all endpoints in one vectorized pass (covers >90% of short organic segments instantly)
    ix0 = np.clip(((x0 - ox) * inv).astype(np.int32), 0, nx - 1)
    iy0 = np.clip(((y0 - oy) * inv).astype(np.int32), 0, ny - 1)
    ix1 = np.clip(((x1 - ox) * inv).astype(np.int32), 0, nx - 1)
    iy1 = np.clip(((y1 - oy) * inv).astype(np.int32), 0, ny - 1)
    grid[iy0, ix0] = True
    grid[iy1, ix1] = True

    step_len = max(res * 0.75, 0.05)
    dists = np.hypot(x1 - x0, y1 - y0)
    long_idx = np.flatnonzero(dists > step_len)
    if long_idx.size > 0:
        # Vectorized batch interpolation for segments longer than 1 pixel
        l_x0 = x0[long_idx]
        l_y0 = y0[long_idx]
        l_dx = x1[long_idx] - l_x0
        l_dy = y1[long_idx] - l_y0
        counts = np.maximum(2, np.ceil(dists[long_idx] / step_len).astype(np.int32))
        max_k = int(counts.max())
        if max_k <= 64 and long_idx.size * max_k <= 250000:
            t = np.linspace(0.0, 1.0, max_k, dtype=np.float64)[None, :]
            xs = l_x0[:, None] + l_dx[:, None] * t
            ys = l_y0[:, None] + l_dy[:, None] * t
            ix = np.clip(((xs - ox) * inv).astype(np.int32), 0, nx - 1)
            iy = np.clip(((ys - oy) * inv).astype(np.int32), 0, ny - 1)
            grid[iy, ix] = True
        else:
            for k in range(long_idx.size):
                c = int(counts[k])
                t = np.linspace(0.0, 1.0, c + 1, dtype=np.float64)
                ix = np.clip(((l_x0[k] + l_dx[k] * t - ox) * inv).astype(np.int32), 0, nx - 1)
                iy = np.clip(((l_y0[k] + l_dy[k] * t - oy) * inv).astype(np.int32), 0, ny - 1)
                grid[iy, ix] = True
    return grid


def _render_ortho_panel(
    segs: list[tuple[tuple[float, float, float], tuple[float, float, float]]],
    colors: list[tuple[int, int, int]],
    title: str,
    *,
    cam_dir: tuple[float, float, float],
    up_dir: tuple[float, float, float],
    size: tuple[int, int] = (720, 520),
    lw: int = 2,
) -> Image.Image:
    img = Image.new("RGB", size, (30, 34, 42))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, size[0], 30], fill=(18, 20, 26))
    draw.text((10, 8), title, fill=(235, 240, 246))
    if not segs:
        draw.text((20, 50), "(no extrusions in region)", fill=(160, 170, 185))
        return img

    arr = np.asarray(segs, dtype=np.float64)
    fwd = np.asarray(cam_dir, dtype=np.float64)
    fwd /= max(float(np.linalg.norm(fwd)), 1e-9)
    up = np.asarray(up_dir, dtype=np.float64)
    right = np.cross(fwd, up)
    rn = float(np.linalg.norm(right))
    if rn < 1e-6:
        right = np.array([1.0, 0.0, 0.0])
    else:
        right /= rn
    up = np.cross(right, fwd)

    pts = arr.reshape(-1, 3)
    rel = pts - pts.mean(axis=0)
    u = rel @ right
    v = rel @ up
    depth = (rel @ fwd).reshape(-1, 2).mean(axis=1)
    u2 = u.reshape(-1, 2)
    v2 = v.reshape(-1, 2)

    pad = 22
    w_eff = size[0] - 2 * pad
    h_eff = size[1] - 30 - 2 * pad
    umin, umax = float(u.min()), float(u.max())
    vmin, vmax = float(v.min()), float(v.max())
    scale = min(w_eff / max(umax - umin, 1e-3), h_eff / max(vmax - vmin, 1e-3))
    cx_p = pad + 0.5 * w_eff
    cy_p = 30 + pad + 0.5 * h_eff
    umid = 0.5 * (umin + umax)
    vmid = 0.5 * (vmin + vmax)

    for k in np.argsort(-depth):
        x0 = cx_p + (u2[k, 0] - umid) * scale
        y0 = cy_p - (v2[k, 0] - vmid) * scale
        x1 = cx_p + (u2[k, 1] - umid) * scale
        y1 = cy_p - (v2[k, 1] - vmid) * scale
        draw.line([x0, y0, x1, y1], fill=colors[int(k)], width=lw)
    return img


def audit_gcode_text(
    text: str,
    *,
    profile: PrinterProfile | None = None,
    source_label: str = "<gcode>",
    log_text: str | None = None,
    project_3mf: Path | None = None,
    min_layer_mm: float | None = None,
    max_volumetric_flow: float | None = None,
    grid_res_mm: float = 0.35,
    board_out: Path | None = None,
    macro_box: tuple[float, float, float, float, float, float] | None = None,
    macro_out: Path | None = None,
) -> dict[str, Any]:
    """Printer- and slicer-agnostic forensic layer-by-layer G-code audit."""
    if profile is None:
        profile, _, _ = load_profile()

    base_check = validate_gcode_text(text, profile=profile, source_label=source_label)
    eff_min_layer = round(0.2 * profile.nozzle_mm, 4) if min_layer_mm is None else float(min_layer_mm)
    max_z_step = round(max(0.45, 1.15 * profile.nozzle_mm), 4)
    has_layer_markers = bool(re.search(r"^\s*;(?:LAYER_CHANGE|LAYER:\s*\d+)", text, re.IGNORECASE | re.MULTILINE))
    has_typed_support = bool(re.search(r"^\s*;TYPE:\s*.*support", text, re.IGNORECASE | re.MULTILINE))

    fil_diams = _parse_comment_floats(text, "filament_diameter")
    fil_diam = fil_diams[0] if (fil_diams and fil_diams[0] > 0.5) else 1.75
    fil_area_mm2 = math.pi * (0.5 * fil_diam) ** 2
    declared_max_flows = [v for v in _parse_comment_floats(text, "filament_max_volumetric_speed") if v > 0]

    layers: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    cur_type = ""
    cur_tool = 0
    cur_f = 0.0
    toolchanges = 0
    seen_first_tool = False
    sub_min_blocks = 0

    abs_xyz = True
    abs_e = True
    cx = cy = cz = ce = 0.0
    ext_by_category: dict[str, float] = defaultdict(float)
    ext_by_type: dict[str, float] = defaultdict(float)
    ext_by_tool_type: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    peak_flow_by_category: dict[str, float] = defaultdict(float)
    peak_flow_by_tool: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    part_fan_by_layer: dict[int, float] = {}
    aux_fan_by_layer: dict[int, float] = {}
    macro_segs: list[tuple[tuple[float, float, float], tuple[float, float, float]]] = []
    macro_cols: list[tuple[int, int, int]] = []
    profile_segs: list[tuple[tuple[float, float, float], tuple[float, float, float]]] = []
    profile_cols: list[tuple[int, int, int]] = []

    def _start_layer(z_val: float | None = None) -> dict[str, Any]:
        entry = {
            "z": z_val,
            "height": None,
            "model_segs": [],
            "supp_segs": [],
            "supp_iface_segs": [],
            "tower_segs": [],
            "l1_segs": [],
            "l1_cols": [],
            "model_e": 0.0,
            "brim_e": 0.0,
            "by_tool_cat": defaultdict(lambda: defaultdict(float)),
        }
        layers.append(entry)
        return entry

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith(";"):
            low = line.lower()
            if low.startswith(";layer_change") or re.match(r"^;layer:\s*\d+", low):
                cur = _start_layer(None)
            elif low.startswith(";z:"):
                try:
                    zv = float(line[3:].strip())
                except ValueError:
                    zv = None
                if zv is not None:
                    if cur is None:
                        cur = _start_layer(zv)
                    elif cur["z"] is None:
                        cur["z"] = zv
            elif low.startswith(";height:"):
                try:
                    hv = float(line[8:].strip())
                except ValueError:
                    hv = None
                if hv is not None:
                    if cur is not None and cur["height"] is None:
                        cur["height"] = hv
                    if 0.0 < hv < eff_min_layer - 1e-4:
                        sub_min_blocks += 1
            elif low.startswith(";type:"):
                cur_type = line[6:].strip()
            continue

        code = line.split(";", 1)[0].strip()
        if not code:
            continue
        first_tok = code.split()[0].upper()

        m_tool = _TOOL_RE.match(code)
        if m_tool:
            nxt = int(m_tool.group(1))
            if seen_first_tool and nxt != cur_tool:
                toolchanges += 1
            cur_tool = nxt
            seen_first_tool = True
            continue

        if first_tok == "G90":
            abs_xyz = True
            continue
        if first_tok == "G91":
            abs_xyz = False
            continue
        if first_tok == "M82":
            abs_e = True
            continue
        if first_tok == "M83":
            abs_e = False
            continue
        if first_tok == "G92":
            for ax, vs in _AXIS_RE.findall(code):
                if ax.upper() == "E":
                    ce = float(vs)
            continue

        # Track part cooling (P0 / default) & auxiliary cooling (P2) fans once body layers begin
        if cur is not None and len(layers) <= 5:
            m_fan = _FAN_RE.match(code)
            if m_fan:
                fparams = {k.upper(): float(v) for k, v in _FAN_PARAM_RE.findall(m_fan.group(1))}
                p_idx = int(fparams.get("P", 0))
                if "S" in fparams:
                    pct = round(min(100.0, max(0.0, (fparams["S"] / 255.0) * 100.0)), 1)
                    lnum = len(layers)
                    if p_idx == 0:
                        part_fan_by_layer[lnum] = max(part_fan_by_layer.get(lnum, 0.0), pct)
                    elif p_idx == 2:
                        aux_fan_by_layer[lnum] = max(aux_fan_by_layer.get(lnum, 0.0), pct)
                continue
            m_foff = _FAN_OFF_RE.match(code)
            if m_foff:
                continue

        m_move = _MOVE_RE.match(code)
        if not m_move:
            continue
        axes = {a.upper(): float(v) for a, v in _AXIS_RE.findall(m_move.group(1))}
        if "F" in axes and axes["F"] > 0:
            cur_f = axes["F"]
        nx_v, ny_v, nz_v = cx, cy, cz
        if abs_xyz:
            if "X" in axes:
                nx_v = axes["X"]
            if "Y" in axes:
                ny_v = axes["Y"]
            if "Z" in axes:
                nz_v = axes["Z"]
        else:
            nx_v += axes.get("X", 0.0)
            ny_v += axes.get("Y", 0.0)
            nz_v += axes.get("Z", 0.0)

        de = 0.0
        if "E" in axes:
            if abs_e:
                de = axes["E"] - ce
                ce = axes["E"]
            else:
                de = axes["E"]
                ce += de

        if de > 1e-5 and (nx_v != cx or ny_v != cy):
            cat = _classify_feature(cur_type)
            # Ignore pre-body start-gcode purge lines before the first explicit layer marker
            if has_layer_markers and cur is None:
                cx, cy, cz = nx_v, ny_v, nz_v
                continue
            if cat == "custom":
                cx, cy, cz = nx_v, ny_v, nz_v
                continue

            # Support slicers without explicit ;LAYER_CHANGE / ;LAYER: markers
            if cur is None:
                cur = _start_layer(nz_v)
            elif cur["z"] is None:
                cur["z"] = nz_v
            elif (not has_layer_markers) and cat == "model" and abs(nz_v - cur["z"]) > 0.03 and cur["model_e"] > 0.0:
                cur = _start_layer(nz_v)

            seg2 = (cx, cy, nx_v, ny_v)
            seg_len = math.hypot(nx_v - cx, ny_v - cy)
            tlabel = f"T{cur_tool}"
            roll_cat = "support" if cat == "support_interface" else cat
            ext_by_category[roll_cat] += de
            ext_by_type[cur_type or "Unknown"] += de
            ext_by_tool_type[tlabel][cur_type or "Unknown"] += de
            cur["by_tool_cat"][roll_cat][tlabel] += de

            if cur_f > 0 and seg_len > 0.05:
                t_sec = seg_len / (cur_f / 60.0)
                if t_sec > 1e-4:
                    vflow = (de * fil_area_mm2) / t_sec
                    if vflow > peak_flow_by_category[roll_cat]:
                        peak_flow_by_category[roll_cat] = vflow
                    if vflow > peak_flow_by_tool[tlabel][roll_cat]:
                        peak_flow_by_tool[tlabel][roll_cat] = vflow

            if cat == "tower":
                cur["tower_segs"].append(seg2)
            elif cat == "support_interface":
                cur["supp_segs"].append(seg2)
                cur["supp_iface_segs"].append(seg2)
            elif cat == "support":
                cur["supp_segs"].append(seg2)
            elif cat == "brim":
                cur["supp_segs"].append(seg2)
                cur["brim_e"] += de
            else:
                cur["model_segs"].append(seg2)
                cur["model_e"] += de

            z_cur = float(cur["z"] if cur["z"] is not None else nz_v)
            col = (
                (255, 220, 0)
                if cat == "support_interface"
                else (72, 185, 96)
                if cat == "support"
                else (150, 155, 165)
                if cat == "tower"
                else _TOOL_PALETTE[cur_tool % len(_TOOL_PALETTE)]
            )

            if board_out is not None and len(layers) == 1:
                cur["l1_segs"].append(((cx, cy, 0.0), (nx_v, ny_v, 0.0)))
                cur["l1_cols"].append(col)

            if macro_box is not None and macro_out is not None:
                bx0, bx1, by0, by1, bz0, bz1 = macro_box
                if bx0 <= nx_v <= bx1 and by0 <= ny_v <= by1 and bz0 <= z_cur <= bz1:
                    if cat == "model":
                        macro_segs.append(((cx, cy, z_cur), (nx_v, ny_v, z_cur)))
                        macro_cols.append(_TOOL_PALETTE[cur_tool % len(_TOOL_PALETTE)])

        cx, cy, cz = nx_v, ny_v, nz_v

    # Keep only layers with actual Z and extrusion (ignore end-gcode empty markers)
    active_layers = [L for L in layers if L["z"] is not None and (L["model_segs"] or L["supp_segs"] or L["tower_segs"])]

    z_gaps: list[dict[str, Any]] = []
    empty_model_layers: list[dict[str, Any]] = []
    min_tower_clearance: float | None = None

    for idx, L in enumerate(active_layers):
        if idx > 0:
            dz = round(float(L["z"]) - float(active_layers[idx - 1]["z"]), 4)
            if dz > max_z_step or dz <= 0.0:
                z_gaps.append({"layer": idx + 1, "prev_z": round(float(active_layers[idx - 1]["z"]), 3), "z": round(float(L["z"]), 3), "dz": dz})
        if L["model_e"] <= 0.0 and idx < len(active_layers) - 1:
            empty_model_layers.append({"layer": idx + 1, "z": round(float(L["z"]), 3)})
        if L["tower_segs"] and (L["model_segs"] or L["supp_segs"]):
            t_xs = [p for s in L["tower_segs"] for p in (s[0], s[2])]
            t_ys = [p for s in L["tower_segs"] for p in (s[1], s[3])]
            m_segs = L["model_segs"] + L["supp_segs"]
            m_xs = [p for s in m_segs for p in (s[0], s[2])]
            m_ys = [p for s in m_segs for p in (s[1], s[3])]
            dx_gap = max(min(m_xs) - max(t_xs), min(t_xs) - max(m_xs), 0.0)
            dy_gap = max(min(m_ys) - max(t_ys), min(t_ys) - max(m_ys), 0.0)
            gap = math.hypot(dx_gap, dy_gap)
            if min_tower_clearance is None or gap < min_tower_clearance:
                min_tower_clearance = gap

    # Layer-by-layer floating island + pendant/cantilever island & Support interface audit
    floating_islands: list[dict[str, Any]] = []
    pendant_islands: list[dict[str, Any]] = []
    l1_footprint_mm2 = 0.0
    if len(active_layers) >= 1:
        # Compute raster bounds strictly from model + support (excluding distant prime tower!)
        ms_xmin, ms_ymin = float("inf"), float("inf")
        ms_xmax, ms_ymax = float("-inf"), float("-inf")
        for L in active_layers:
            for s in L["model_segs"]:
                ms_xmin = min(ms_xmin, s[0], s[2])
                ms_xmax = max(ms_xmax, s[0], s[2])
                ms_ymin = min(ms_ymin, s[1], s[3])
                ms_ymax = max(ms_ymax, s[1], s[3])
            for s in L["supp_segs"]:
                ms_xmin = min(ms_xmin, s[0], s[2])
                ms_xmax = max(ms_xmax, s[0], s[2])
                ms_ymin = min(ms_ymin, s[1], s[3])
                ms_ymax = max(ms_ymax, s[1], s[3])
        if ms_xmin < ms_xmax and ms_ymin < ms_ymax:
            ox = ms_xmin - 2.0
            oy = ms_ymin - 2.0
            span_x = max(ms_xmax - ox + 2.0, 10.0)
            span_y = max(ms_ymax - oy + 2.0, 10.0)
        else:
            ox, oy = 0.0, 0.0
            span_x, span_y = float(profile.bed_mm[0]), float(profile.bed_mm[1])

        res = max(float(grid_res_mm), max(span_x, span_y) / 900.0)
        nx = int(math.ceil(span_x / res)) + 2
        ny = int(math.ceil(span_y / res)) + 2
        # Lateral tolerance ~2.5 * nozzle_mm (normal overhang/bridge reach)
        dil_r = max(1, int(round((2.5 * profile.nozzle_mm) / res)))
        dil_k = 2 * dil_r + 1
        # Tighter contact radius (~1.5 * nozzle_mm) to verify real Support interface directly under pendant tips
        tight_r = max(1, int(round((1.5 * profile.nozzle_mm) / res)))
        tight_k = 2 * tight_r + 1
        struct_conn = np.ones((3, 3), dtype=bool)

        prev_grids: list[np.ndarray] = []
        prev_supp_grids: list[np.ndarray] = []
        prev_si_grids: list[np.ndarray] = []
        prev_body_grids: list[np.ndarray] = []
        active_pendants: list[dict[str, Any]] = []
        closed_pendants: list[dict[str, Any]] = []
        seen_base_model = False

        def _bbox_overlaps(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
            return a[0] < b[1] and b[0] < a[1] and a[2] < b[3] and b[2] < a[3]

        def _make_dil_crop(y0: int, y1: int, x0: int, x1: int, sub: np.ndarray) -> tuple[tuple[int, int, int, int], np.ndarray]:
            py0 = max(0, y0 - dil_r)
            py1 = min(ny, y1 + dil_r)
            px0 = max(0, x0 - dil_r)
            px1 = min(nx, x1 + dil_r)
            buf = np.zeros((py1 - py0, px1 - px0), dtype=bool)
            buf[y0 - py0 : y1 - py0, x0 - px0 : x1 - px0] = sub
            return (py0, py1, px0, px1), maximum_filter(buf, size=dil_k)

        for idx, L in enumerate(active_layers):
            m_grid = _rasterize(L["model_segs"], ox=ox, oy=oy, res=res, nx=nx, ny=ny)
            s_grid = _rasterize(L["supp_segs"], ox=ox, oy=oy, res=res, nx=nx, ny=ny)
            si_grid = _rasterize(L["supp_iface_segs"], ox=ox, oy=oy, res=res, nx=nx, ny=ny)
            comb = m_grid | s_grid
            z_cur = float(L["z"])

            if idx == 0:
                l1_footprint_mm2 = round(float(m_grid.sum()) * res * res, 1)

            cur_body_grid = np.zeros_like(m_grid)
            if not m_grid.any():
                prev_grids.append(comb)
                prev_supp_grids.append(s_grid)
                prev_si_grids.append(si_grid)
                if len(prev_grids) > 4:
                    prev_grids.pop(0)
                if len(prev_supp_grids) > 4:
                    prev_supp_grids.pop(0)
                if len(prev_si_grids) > 5:
                    prev_si_grids.pop(0)
                continue

            if not seen_base_model:
                # First layer with model geometry establishes bed/raft-connected body
                cur_body_grid = m_grid.copy()
                seen_base_model = True
            else:
                # 1. Floating island check (unsupported by either model or support in last 3 layers)
                under = np.zeros_like(m_grid)
                for pg in prev_grids[-3:]:
                    under |= pg
                under_dil = maximum_filter(under, size=dil_k)

                # 2. Pendant / cantilever tracking (components born above bed, isolated from main body)
                body_under = np.zeros_like(m_grid)
                for bg in prev_body_grids[-2:]:
                    body_under |= bg
                body_dil = maximum_filter(body_under, size=dil_k)

                si_under = np.zeros_like(m_grid)
                for sg in prev_si_grids[-4:]:
                    si_under |= sg
                has_si_under = bool(si_under.any())

                supp_under = np.zeros_like(m_grid)
                for spg in prev_supp_grids[-3:]:
                    supp_under |= spg
                supp_under_dil = maximum_filter(supp_under, size=dil_k) if supp_under.any() else None

                # Keep live pendants within 4-layer gap; dilate only their compact local crop
                live_pendants: list[dict[str, Any]] = []
                for p in active_pendants:
                    if idx - p["last_idx"] <= 4:
                        if p.get("dil_dirty", True):
                            p["dil_bbox"], p["dil_crop"] = _make_dil_crop(*p["crop_bbox"], p["crop_mask"])
                            p["dil_dirty"] = False
                        live_pendants.append(p)
                    else:
                        closed_pendants.append(p)
                active_pendants = list(live_pendants)

                labeled, n_comp = label(m_grid, structure=struct_conn)
                slices = find_objects(labeled)

                for cid, slc in enumerate(slices, start=1):
                    if slc is None:
                        continue
                    sy, sx = slc
                    y0, y1 = int(sy.start), int(sy.stop)
                    x0, x1 = int(sx.start), int(sx.stop)
                    csub = labeled[sy, sx] == cid
                    n_px = int(csub.sum())
                    cys, cxs = np.where(csub)
                    cx_mm = float((cxs.mean() + x0) * res + ox)
                    cy_mm = float((cys.mean() + y0) * res + oy)

                    if n_px >= 3 and not (csub & under_dil[sy, sx]).any():
                        floating_islands.append(
                            {
                                "layer": idx + 1,
                                "z_mm": round(z_cur, 2),
                                "approx_area_mm2": round(n_px * res * res, 2),
                                "center_xy_mm": [round(cx_mm, 1), round(cy_mm, 1)],
                            }
                        )

                    if n_px < 1:
                        continue

                    touches_body = bool((csub & body_dil[sy, sx]).any())
                    cbbox = (y0, y1, x0, x1)
                    touched: list[dict[str, Any]] = []
                    for p in live_pendants:
                        if p not in active_pendants:
                            continue
                        pb = p["dil_bbox"]
                        if not _bbox_overlaps(cbbox, pb):
                            continue
                        iy0, iy1 = max(y0, pb[0]), min(y1, pb[1])
                        ix0, ix1 = max(x0, pb[2]), min(x1, pb[3])
                        if (csub[iy0 - y0 : iy1 - y0, ix0 - x0 : ix1 - x0] & p["dil_crop"][iy0 - pb[0] : iy1 - pb[0], ix0 - pb[2] : ix1 - pb[2]]).any():
                            touched.append(p)

                    def _count_si_crop() -> int:
                        if not has_si_under:
                            return 0
                        py0 = max(0, y0 - tight_r)
                        py1 = min(ny, y1 + tight_r)
                        px0 = max(0, x0 - tight_r)
                        px1 = min(nx, x1 + tight_r)
                        sub_si = si_under[py0:py1, px0:px1]
                        if not sub_si.any():
                            return 0
                        buf = np.zeros((py1 - py0, px1 - px0), dtype=bool)
                        buf[y0 - py0 : y1 - py0, x0 - px0 : x1 - px0] = csub
                        return int((maximum_filter(buf, size=tight_k) & sub_si).sum())

                    if touches_body:
                        cur_body_grid[sy, sx] |= csub
                        for p in touched:
                            p["merged"] = True
                            p["merge_layer"] = idx + 1
                            p["merge_z_mm"] = z_cur
                            closed_pendants.append(p)
                            active_pendants.remove(p)
                    elif touched:
                        p0 = touched[0]
                        prev_idx = p0["last_idx"]
                        p0["last_idx"] = idx
                        p0["last_layer"] = idx + 1
                        p0["last_z_mm"] = z_cur
                        if prev_idx == idx:
                            ob = p0["crop_bbox"]
                            ny0, ny1 = min(ob[0], y0), max(ob[1], y1)
                            nx0, nx1 = min(ob[2], x0), max(ob[3], x1)
                            merged_m = np.zeros((ny1 - ny0, nx1 - nx0), dtype=bool)
                            merged_m[ob[0] - ny0 : ob[1] - ny0, ob[2] - nx0 : ob[3] - nx0] |= p0["crop_mask"]
                            merged_m[y0 - ny0 : y1 - ny0, x0 - nx0 : x1 - nx0] |= csub
                            p0["crop_bbox"] = (ny0, ny1, nx0, nx1)
                            p0["crop_mask"] = merged_m
                        else:
                            p0["crop_bbox"] = cbbox
                            p0["crop_mask"] = csub.copy()
                            p0["detached_layers"] += 1
                        p0["max_px"] = max(p0["max_px"], n_px)
                        p0["dil_dirty"] = True
                        drift = math.hypot(cx_mm - p0["birth_xy_mm"][0], cy_mm - p0["birth_xy_mm"][1])
                        if drift > p0["lateral_drift_mm"]:
                            p0["lateral_drift_mm"] = drift
                        if supp_under_dil is not None and idx - p0["birth_idx"] <= 2:
                            if (csub & supp_under_dil[sy, sx]).any():
                                p0["birth_supported"] = True
                        si_hit = _count_si_crop()
                        if si_hit > 0:
                            p0["under_interface_px"] += si_hit
                            if idx - p0["birth_idx"] <= 3:
                                p0["birth_interface_px"] += si_hit
                        for extra in touched[1:]:
                            p0["birth_supported"] = p0["birth_supported"] or extra["birth_supported"]
                            p0["birth_interface_px"] += extra["birth_interface_px"]
                            p0["under_interface_px"] += extra["under_interface_px"]
                            p0["max_px"] = max(p0["max_px"], extra["max_px"])
                            active_pendants.remove(extra)
                    else:
                        # New detached pendant island born at Z > bed (even 1-2 px pointed tips!)
                        si_hit = _count_si_crop()
                        born_supported = bool(
                            supp_under_dil is not None and (csub & supp_under_dil[sy, sx]).any()
                        )
                        active_pendants.append(
                            {
                                "birth_idx": idx,
                                "birth_layer": idx + 1,
                                "birth_z_mm": z_cur,
                                "birth_xy_mm": [round(cx_mm, 1), round(cy_mm, 1)],
                                "birth_area_mm2": round(n_px * res * res, 2),
                                "max_px": n_px,
                                "last_idx": idx,
                                "last_layer": idx + 1,
                                "last_z_mm": z_cur,
                                "crop_bbox": cbbox,
                                "crop_mask": csub.copy(),
                                "dil_dirty": True,
                                "detached_layers": 1,
                                "lateral_drift_mm": 0.0,
                                "birth_supported": born_supported,
                                "birth_interface_px": si_hit,
                                "under_interface_px": si_hit,
                                "merged": False,
                                "merge_layer": None,
                                "merge_z_mm": None,
                            }
                        )

            prev_body_grids.append(cur_body_grid)
            if len(prev_body_grids) > 3:
                prev_body_grids.pop(0)
            prev_grids.append(comb)
            if len(prev_grids) > 4:
                prev_grids.pop(0)
            prev_supp_grids.append(s_grid)
            if len(prev_supp_grids) > 4:
                prev_supp_grids.pop(0)
            prev_si_grids.append(si_grid)
            if len(prev_si_grids) > 5:
                prev_si_grids.pop(0)

        existing_float_keys = {(fi["layer"], round(fi["center_xy_mm"][0]), round(fi["center_xy_mm"][1])) for fi in floating_islands}
        for p in closed_pendants + active_pendants:
            end_z = p["merge_z_mm"] if p["merge_z_mm"] is not None else p["last_z_mm"]
            det_h = round(float(end_z) - float(p["birth_z_mm"]), 2)
            # Catch pointed unsupported floating cones that started as 1-2 px tips in mid-air
            if (not p["birth_supported"]) and p["max_px"] >= 3 and (p["detached_layers"] >= 2 or det_h >= 0.4):
                fkey = (p["birth_layer"], round(p["birth_xy_mm"][0]), round(p["birth_xy_mm"][1]))
                if fkey not in existing_float_keys:
                    existing_float_keys.add(fkey)
                    floating_islands.append(
                        {
                            "layer": p["birth_layer"],
                            "z_mm": round(float(p["birth_z_mm"]), 2),
                            "approx_area_mm2": round(p["max_px"] * res * res, 2),
                            "center_xy_mm": p["birth_xy_mm"],
                            "pointed_tip_unsupported": True,
                        }
                    )
            if det_h >= 4.0 or p["detached_layers"] >= 25:
                birth_si_mm2 = round(p["birth_interface_px"] * res * res, 2)
                pendant_islands.append(
                    {
                        "birth_layer": p["birth_layer"],
                        "birth_z_mm": round(float(p["birth_z_mm"]), 2),
                        "merge_z_mm": round(float(end_z), 2),
                        "merged": bool(p["merged"]),
                        "detached_height_mm": det_h,
                        "detached_layers": int(p["detached_layers"]),
                        "lateral_drift_mm": round(float(p["lateral_drift_mm"]), 2),
                        "birth_xy_mm": p["birth_xy_mm"],
                        "birth_support_interface_mm2": birth_si_mm2,
                        "total_support_interface_mm2": round(p["under_interface_px"] * res * res, 2),
                        "has_solid_support_interface": birth_si_mm2 >= 0.5,
                    }
                )
        pendant_islands.sort(key=lambda d: -d["detached_height_mm"])

    total_e = sum(ext_by_category.values())
    model_e = ext_by_category.get("model", 0.0)
    supp_e = ext_by_category.get("support", 0.0)
    tower_e = ext_by_category.get("tower", 0.0)
    gap_e = sum(v for k, v in ext_by_type.items() if "gap" in k.lower())
    supp_iface_e = sum(v for k, v in ext_by_type.items() if "support" in k.lower() and "interface" in k.lower())

    layer1_tools: dict[str, dict[str, float]] = {}
    layer1_height_mm: float | None = None
    layer1_brim_e = 0.0
    if active_layers:
        for cat, tdict in active_layers[0]["by_tool_cat"].items():
            layer1_tools[cat] = {t: round(v, 2) for t, v in sorted(tdict.items())}
        layer1_height_mm = round(
            float(active_layers[0]["height"] if active_layers[0]["height"] is not None else active_layers[0]["z"]),
            3,
        )
        layer1_brim_e = round(float(active_layers[0].get("brim_e", 0.0)), 2)

    part_fan_l1_2 = max(part_fan_by_layer.get(1, 0.0), part_fan_by_layer.get(2, 0.0))
    aux_fan_l1_3 = max(aux_fan_by_layer.get(1, 0.0), aux_fan_by_layer.get(2, 0.0), aux_fan_by_layer.get(3, 0.0))
    total_height_mm = round(float(active_layers[-1]["z"]), 2) if active_layers else 0.0

    first_layer_audit = {
        "layer1_height_mm": layer1_height_mm,
        "model_footprint_mm2": l1_footprint_mm2,
        "brim_e_mm": layer1_brim_e,
        "part_fan_max_l1_l2_pct": part_fan_l1_2,
        "aux_fan_max_l1_l3_pct": aux_fan_l1_3,
    }

    volumetric_flow_audit: dict[str, Any] = {
        "filament_diameter_mm": fil_diam,
        "peak_by_category_mm3_s": {k: round(v, 2) for k, v in sorted(peak_flow_by_category.items())},
        "peak_by_tool_mm3_s": {
            t: {k: round(v, 2) for k, v in sorted(d.items())}
            for t, d in sorted(peak_flow_by_tool.items())
        },
        "declared_max_volumetric_speed_mm3_s": declared_max_flows,
        "checked_limit_mm3_s": max_volumetric_flow,
    }

    log_hits = _scan_slicer_log(log_text) if log_text else []
    archive_info = inspect_project_3mf(project_3mf) if project_3mf is not None else None

    # Optional visual exports (real extruded toolpaths!)
    board_saved: str | None = None
    if board_out is not None and active_layers:
        board_out.parent.mkdir(parents=True, exist_ok=True)
        # Sample evenly across full Z height so tall fine-layer prints render 0%..100% cleanly
        z_stride = max(1, len(active_layers) // 160)
        for l_idx, L in enumerate(active_layers):
            z_cur = float(L["z"])
            # Always include yellow Support interface layers; stride dense model/support layers
            for s in L["supp_iface_segs"][:: max(1, len(L["supp_iface_segs"]) // 120)]:
                profile_segs.append(((s[0], s[1], z_cur), (s[2], s[3], z_cur)))
                profile_cols.append((255, 220, 0))
            if l_idx % z_stride == 0 or l_idx == len(active_layers) - 1:
                s_step = max(1, len(L["supp_segs"]) // 180)
                for s in L["supp_segs"][::s_step]:
                    profile_segs.append(((s[0], s[1], z_cur), (s[2], s[3], z_cur)))
                    profile_cols.append((72, 185, 96))
                m_step = max(1, len(L["model_segs"]) // 280)
                for s in L["model_segs"][::m_step]:
                    profile_segs.append(((s[0], s[1], z_cur), (s[2], s[3], z_cur)))
                    profile_cols.append((225, 232, 245))
        p_l1 = _render_ortho_panel(
            active_layers[0]["l1_segs"],
            active_layers[0]["l1_cols"],
            f"1. LAYER 1 (Z={active_layers[0]['z']:.2f} mm)",
            cam_dir=(0.0, 0.0, -1.0),
            up_dir=(0.0, 1.0, 0.0),
            lw=2,
        )
        p_xz = _render_ortho_panel(
            profile_segs,
            profile_cols,
            f"2. PROFILO FRONTALE XZ ({len(active_layers)} layer, giallo=Interface)",
            cam_dir=(0.0, 1.0, 0.0),
            up_dir=(0.0, 0.0, 1.0),
            lw=1,
        )
        canvas = Image.new("RGB", (720 * 2 + 12, 520 + 8), (14, 16, 20))
        canvas.paste(p_l1, (4, 4))
        canvas.paste(p_xz, (728, 4))
        canvas.save(board_out)
        board_saved = str(board_out.resolve())

    macro_saved: str | None = None
    if macro_box is not None and macro_out is not None:
        macro_out.parent.mkdir(parents=True, exist_ok=True)
        p_m = _render_ortho_panel(
            macro_segs,
            macro_cols,
            f"MACRO G-CODE {macro_box}",
            cam_dir=(0.0, 0.92, -0.39),
            up_dir=(0.0, 0.0, 1.0),
            size=(900, 680),
            lw=3,
        )
        p_m.save(macro_out)
        macro_saved = str(macro_out.resolve())

    issues: list[dict[str, Any]] = list(base_check.get("issues") or [])
    if floating_islands:
        issues.append(
            {
                "code": "floating_islands",
                "severity": "error",
                "detail": f"{len(floating_islands)} unsupported floating island(s) detected (first at layer {floating_islands[0]['layer']}, Z={floating_islands[0]['z_mm']} mm).",
            }
        )
    if empty_model_layers:
        issues.append(
            {
                "code": "empty_model_layers",
                "severity": "error",
                "detail": f"{len(empty_model_layers)} empty model layer(s) detected (first at layer {empty_model_layers[0]['layer']}).",
            }
        )
    if z_gaps:
        issues.append(
            {
                "code": "z_continuity_gap",
                "severity": "warning",
                "detail": f"{len(z_gaps)} unusual Z step(s) detected (> {max_z_step} mm or <= 0).",
            }
        )
    if sub_min_blocks > 0:
        issues.append(
            {
                "code": "sub_min_layer_height",
                "severity": "warning",
                "detail": f"{sub_min_blocks} layer/sub-layer block(s) below {eff_min_layer:.3f} mm (0.2x nozzle {profile.nozzle_mm} mm).",
            }
        )
    if min_tower_clearance is not None and min_tower_clearance < 1.0:
        issues.append(
            {
                "code": "tower_clearance_low",
                "severity": "error",
                "detail": f"Prime tower clearance to model/supports is only {min_tower_clearance:.2f} mm (< 1.0 mm risk of collision).",
            }
        )
    if log_hits:
        issues.append(
            {
                "code": "slicer_log_critical",
                "severity": "error",
                "detail": f"{len(log_hits)} critical slicer log warning(s): {log_hits[0]['code']} ({log_hits[0]['line']}).",
            }
        )
    if archive_info and archive_info.get("build_items", 0) > 1:
        issues.append(
            {
                "code": "multiple_build_items",
                "severity": "warning",
                "detail": f"3MF archive has {archive_info['build_items']} build items; verify no overlapping duplicates on the plate.",
            }
        )

    # Pendant / cantilever island interface guard (catches hollow 1-wall tree supports with 0 Support interface)
    hollow_pendants = [p for p in pendant_islands if has_typed_support and not p["has_solid_support_interface"]]
    if hollow_pendants:
        worst = hollow_pendants[0]
        sev = "error" if worst["detached_height_mm"] >= 8.0 else "warning"
        issues.append(
            {
                "code": "pendant_island_missing_interface",
                "severity": sev,
                "detail": (
                    f"{len(hollow_pendants)} high-leverage pendant island(s) lack solid Support interface under their tip "
                    f"(worst: Z={worst['birth_z_mm']}..{worst['merge_z_mm']} mm, {worst['detached_height_mm']} mm / "
                    f"{worst['detached_layers']} layers, drift {worst['lateral_drift_mm']} mm, birth interface 0.00 mm²). "
                    "Hollow 1-wall tree tips risk knock-off; reinforce with solid support interface and 2-wall branches."
                ),
            }
        )

    # First-layer bed adhesion & premature cooling guards (universal across FDM printers)
    thin_l1_thresh = round(0.35 * profile.nozzle_mm, 3)
    if (
        layer1_height_mm is not None
        and layer1_height_mm < thin_l1_thresh
        and l1_footprint_mm2 > 0
        and l1_footprint_mm2 < 500.0
        and total_height_mm > 25.0
    ):
        issues.append(
            {
                "code": "thin_first_layer",
                "severity": "warning",
                "detail": (
                    f"Layer 1 height is {layer1_height_mm:.2f} mm (< {thin_l1_thresh:.2f} mm for {profile.nozzle_mm} mm nozzle) "
                    f"with small contact footprint ({l1_footprint_mm2:.1f} mm²) on a {total_height_mm:.1f} mm tall print; "
                    "prefer ~0.5x nozzle_mm (e.g. 0.20 mm on 0.4 mm nozzle) at slow Layer 1 speed for textured/PEI adhesion."
                ),
            }
        )
    if part_fan_l1_2 >= 80.0 and total_height_mm > 25.0 and 0 < l1_footprint_mm2 < 600.0:
        issues.append(
            {
                "code": "premature_part_fan",
                "severity": "warning",
                "detail": (
                    f"Part cooling fan reaches {part_fan_l1_2:.0f}% on Layer 1–2 with small bed footprint "
                    f"({l1_footprint_mm2:.1f} mm²); disable cooling for the first 2–3 layers."
                ),
            }
        )
    if aux_fan_l1_3 >= 50.0:
        issues.append(
            {
                "code": "premature_aux_fan",
                "severity": "warning",
                "detail": (
                    f"Auxiliary chamber/side fan (M106 P2) reaches {aux_fan_l1_3:.0f}% within Layers 1–3; "
                    "reduce or delay auxiliary airflow to prevent asymmetric warping or prime-tower detachment."
                ),
            }
        )

    # Real peak volumetric flow guard (model/support continuous flow vs brief prime-tower ramming)
    flow_limit = max_volumetric_flow
    if flow_limit is None and declared_max_flows:
        flow_limit = min(declared_max_flows)
    if flow_limit is not None and peak_flow_by_category:
        over = [
            (cat, val)
            for cat, val in peak_flow_by_category.items()
            if val > flow_limit * (1.35 if cat == "tower" else 1.15)
        ]
        if over:
            over.sort(key=lambda kv: -kv[1])
            worst_cat, worst_val = over[0]
            issues.append(
                {
                    "code": "volumetric_flow_exceeded",
                    "severity": "warning",
                    "detail": (
                        f"Peak real volumetric flow on '{worst_cat}' reaches {worst_val:.1f} mm³/s "
                        f"(> {flow_limit:.1f} mm³/s filament limit); check ramming flow and max volumetric speed "
                        "especially for Matte/standard PLA spools."
                    ),
                }
            )

    errors = [i for i in issues if i["severity"] == "error"]
    ok = bool(base_check.get("ok")) and len(errors) == 0

    return {
        "ok": ok,
        "tool": "u1-audit-gcode",
        "src": source_label,
        "printer": profile.name,
        "nozzle_mm": profile.nozzle_mm,
        "min_layer_threshold_mm": eff_min_layer,
        "check_gcode_ok": bool(base_check.get("ok")),
        "summary_it": base_check.get("summary_it"),
        "metadata": base_check.get("metadata"),
        "layers_counted": len(active_layers),
        "z_range_mm": (
            [round(float(active_layers[0]["z"]), 2), round(float(active_layers[-1]["z"]), 2)]
            if active_layers
            else None
        ),
        "toolchanges": toolchanges,
        "extrusion_pct": {
            "model_pct": round(100.0 * model_e / total_e, 2) if total_e > 0 else 0.0,
            "support_pct": round(100.0 * supp_e / total_e, 2) if total_e > 0 else 0.0,
            "support_interface_e_mm": round(supp_iface_e, 2),
            "prime_tower_pct": round(100.0 * tower_e / total_e, 2) if total_e > 0 else 0.0,
            "support_to_model_ratio_pct": round(100.0 * supp_e / model_e, 2) if model_e > 0 else 0.0,
            "gap_infill_pct": round(100.0 * gap_e / total_e, 2) if total_e > 0 else 0.0,
        },
        "layer1_tools": layer1_tools,
        "first_layer_audit": first_layer_audit,
        "volumetric_flow_audit": volumetric_flow_audit,
        "per_tool_feature_e_mm": {
            t: {k: round(v, 2) for k, v in sorted(d.items())}
            for t, d in sorted(ext_by_tool_type.items())
        },
        "sub_min_layer_blocks": sub_min_blocks,
        "floating_islands_count": len(floating_islands),
        "floating_islands": floating_islands[:20],
        "pendant_islands_count": len(pendant_islands),
        "pendant_islands": pendant_islands[:20],
        "z_gaps": z_gaps[:20],
        "empty_model_layers": empty_model_layers[:20],
        "min_tower_clearance_mm": round(min_tower_clearance, 2) if min_tower_clearance is not None else None,
        "log_warnings": log_hits[:20],
        **({"project_3mf": archive_info} if archive_info is not None else {}),
        **({"board_png": board_saved} if board_saved is not None else {}),
        **({"macro_png": macro_saved} if macro_saved is not None else {}),
        "issues": issues,
    }


def audit_gcode_file(
    path: Path,
    *,
    profile: PrinterProfile | None = None,
    log_path: Path | None = None,
    project_3mf: Path | None = None,
    min_layer_mm: float | None = None,
    max_volumetric_flow: float | None = None,
    grid_res_mm: float = 0.35,
    board_out: Path | None = None,
    macro_box: tuple[float, float, float, float, float, float] | None = None,
    macro_out: Path | None = None,
) -> dict[str, Any]:
    path = path.resolve()
    if not path.is_file():
        return {"ok": False, "tool": "u1-audit-gcode", "error": f"file not found: {path}"}

    log_text = log_path.read_text(encoding="utf-8", errors="replace") if (log_path and log_path.is_file()) else None
    if path.suffix.lower() == ".3mf":
        try:
            text, member = extract_gcode_from_3mf(path)
        except zipfile.BadZipFile:
            return {"ok": False, "tool": "u1-audit-gcode", "error": f"invalid 3MF zip archive: {path}"}
        if text is None:
            # Project-only .3mf (no sliced G-code yet): still return structured archive inspection!
            info = inspect_project_3mf(path)
            return {
                "ok": bool(info.get("ok")) and info.get("build_items", 0) <= 1,
                "tool": "u1-audit-gcode",
                "mode": "project_3mf_only",
                "project_3mf": info,
                "hint": "No sliced G-code inside this .3mf. Slice it first (or pass plate_1.gcode) for full layer-by-layer audit.",
            }
        return audit_gcode_text(
            text,
            profile=profile,
            source_label=f"{path}::{member}",
            log_text=log_text,
            project_3mf=project_3mf or path,
            min_layer_mm=min_layer_mm,
            max_volumetric_flow=max_volumetric_flow,
            grid_res_mm=grid_res_mm,
            board_out=board_out,
            macro_box=macro_box,
            macro_out=macro_out,
        )

    text = path.read_text(encoding="utf-8", errors="replace")
    return audit_gcode_text(
        text,
        profile=profile,
        source_label=str(path),
        log_text=log_text,
        project_3mf=project_3mf,
        min_layer_mm=min_layer_mm,
        max_volumetric_flow=max_volumetric_flow,
        grid_res_mm=grid_res_mm,
        board_out=board_out,
        macro_box=macro_box,
        macro_out=macro_out,
    )


def _parse_macro_box(raw: str) -> tuple[float, float, float, float, float, float]:
    parts = [float(x.strip()) for x in raw.split(",")]
    if len(parts) != 6 or parts[0] >= parts[1] or parts[2] >= parts[3] or parts[4] >= parts[5]:
        raise ValueError("macro-box must be xmin,xmax,ymin,ymax,zmin,zmax with min < max")
    return (parts[0], parts[1], parts[2], parts[3], parts[4], parts[5])


def main(argv: list[str] | None = None) -> int:
    load_dotenv(repo_root())
    p = argparse.ArgumentParser(
        prog="u1 audit-gcode",
        description=(
            "Universal layer-by-layer forensic G-code & 3MF audit "
            "(floating & pendant islands + Support interface, Layer 1 & cooling, peak volumetric flow, Z gaps, tower clearance, visual toolpaths)"
        ),
    )
    p.add_argument("file", type=Path, help=".gcode, .gco, .gcode.3mf, or project .3mf")
    p.add_argument("--log", type=Path, default=None, help="optional slicer stdout/stderr log file")
    p.add_argument("--project-3mf", type=Path, default=None, help="optional source project .3mf for multi-object/paint checks")
    p.add_argument("--min-layer-mm", type=float, default=None, help="minimum safe layer height (defaults to 0.2 * active nozzle_mm)")
    p.add_argument("--max-volumetric-flow", type=float, default=None, help="optional max safe volumetric flow in mm3/s (overrides G-code comment)")
    p.add_argument("--grid-res-mm", type=float, default=0.35, help="raster resolution in mm for island detection")
    p.add_argument("--board", type=Path, default=None, help="optional output PNG for Layer 1 + XZ diagnostic board")
    p.add_argument("--macro-box", type=str, default=None, help="optional xmin,xmax,ymin,ymax,zmin,zmax box for 3D G-code macro PNG")
    p.add_argument("--macro-out", type=Path, default=None, help="output PNG path for --macro-box")
    p.add_argument("--profile", type=Path, default=None, help="explicit printer profile JSON path")
    args = p.parse_args(argv)

    profile, _, _ = load_profile(explicit_path=args.profile)
    mbox = None
    if args.macro_box:
        try:
            mbox = _parse_macro_box(args.macro_box)
        except ValueError as exc:
            return emit({"ok": False, "tool": "u1-audit-gcode", "error": str(exc)})
    return emit(
        audit_gcode_file(
            args.file,
            profile=profile,
            log_path=args.log,
            project_3mf=args.project_3mf,
            min_layer_mm=args.min_layer_mm,
            max_volumetric_flow=args.max_volumetric_flow,
            grid_res_mm=args.grid_res_mm,
            board_out=args.board,
            macro_box=mbox,
            macro_out=args.macro_out,
        )
    )
