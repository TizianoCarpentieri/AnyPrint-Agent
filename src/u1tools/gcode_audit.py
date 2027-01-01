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
from scipy.ndimage import binary_dilation, label

from u1tools.gcode_check import extract_gcode_from_3mf, validate_gcode_text
from u1tools.iojson import emit
from u1tools.paths import load_dotenv, repo_root
from u1tools.profile import PrinterProfile, load_profile

_MOVE_RE = re.compile(r"^\s*G0*[0123]\b(.*)$", re.IGNORECASE)
_AXIS_RE = re.compile(r"\b([XYZEF])\s*([-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+))", re.IGNORECASE)
_TOOL_RE = re.compile(r"^\s*T(\d+)\b", re.IGNORECASE)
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
            for member in model_members:
                xml_txt = z.read(member).decode("utf-8", errors="replace")
                objects += len(re.findall(r"<object\b", xml_txt))
                build_items += len(re.findall(r"<item\b", xml_txt))
                paint_color_tris += len(re.findall(r'paint_color="', xml_txt))
                paint_seam_tris += len(re.findall(r'paint_seam="', xml_txt))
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
        return "support"
    if "brim" in low or "skirt" in low:
        return "brim"
    if low == "custom":
        return "custom"
    return "model"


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
    step_len = max(res * 0.6, 0.05)
    for x0, y0, x1, y1 in segs:
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(math.ceil(dist / step_len)))
        xs = np.linspace(x0, x1, steps + 1)
        ys = np.linspace(y0, y1, steps + 1)
        ix = np.clip(((xs - ox) / res).astype(np.int32), 0, nx - 1)
        iy = np.clip(((ys - oy) / res).astype(np.int32), 0, ny - 1)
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

    layers: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    cur_type = ""
    cur_tool = 0
    toolchanges = 0
    seen_first_tool = False
    sub_min_blocks = 0

    abs_xyz = True
    abs_e = True
    cx = cy = cz = ce = 0.0
    ext_by_category: dict[str, float] = defaultdict(float)
    ext_by_type: dict[str, float] = defaultdict(float)
    ext_by_tool_type: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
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
            "tower_segs": [],
            "l1_segs": [],
            "l1_cols": [],
            "model_e": 0.0,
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

        m_move = _MOVE_RE.match(code)
        if not m_move:
            continue
        axes = {a.upper(): float(v) for a, v in _AXIS_RE.findall(m_move.group(1))}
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
            tlabel = f"T{cur_tool}"
            ext_by_category[cat] += de
            ext_by_type[cur_type or "Unknown"] += de
            ext_by_tool_type[tlabel][cur_type or "Unknown"] += de
            cur["by_tool_cat"][cat][tlabel] += de

            if cat == "tower":
                cur["tower_segs"].append(seg2)
            elif cat in {"support", "brim"}:
                cur["supp_segs"].append(seg2)
            else:
                cur["model_segs"].append(seg2)
                cur["model_e"] += de

            z_cur = float(cur["z"] if cur["z"] is not None else nz_v)
            col = (72, 185, 96) if cat == "support" else (150, 155, 165) if cat == "tower" else _TOOL_PALETTE[cur_tool % len(_TOOL_PALETTE)]

            if board_out is not None:
                if len(layers) == 1:
                    cur["l1_segs"].append(((cx, cy, 0.0), (nx_v, ny_v, 0.0)))
                    cur["l1_cols"].append(col)
                if cat in {"model", "support"} and (cur_type in {"Outer wall", "Overhang wall", "Top surface", "Support", ""} or len(profile_segs) < 5000):
                    # Downsample mildly for very large G-codes to keep board render fast
                    if len(profile_segs) < 120000:
                        profile_segs.append(((cx, cy, z_cur), (nx_v, ny_v, z_cur)))
                        profile_cols.append(col)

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

    # Layer-by-layer floating island check (rasterized over actual bed/extrusion bounds)
    floating_islands: list[dict[str, Any]] = []
    if len(active_layers) >= 2:
        bbox = base_check.get("extrusion_bbox")
        if bbox:
            ox = float(bbox["min_mm"][0]) - 2.0
            oy = float(bbox["min_mm"][1]) - 2.0
            span_x = max(float(bbox["max_mm"][0]) - ox + 2.0, 10.0)
            span_y = max(float(bbox["max_mm"][1]) - oy + 2.0, 10.0)
        else:
            ox, oy = 0.0, 0.0
            span_x, span_y = float(profile.bed_mm[0]), float(profile.bed_mm[1])

        res = max(float(grid_res_mm), max(span_x, span_y) / 900.0)
        nx = int(math.ceil(span_x / res)) + 2
        ny = int(math.ceil(span_y / res)) + 2
        # Lateral tolerance ~2.5 * nozzle_mm (normal overhang/bridge reach)
        dil_r = max(1, int(round((2.5 * profile.nozzle_mm) / res)))
        struct_dil = np.ones((2 * dil_r + 1, 2 * dil_r + 1), dtype=bool)
        struct_conn = np.ones((3, 3), dtype=bool)

        prev_grids: list[np.ndarray] = []
        for idx, L in enumerate(active_layers):
            m_grid = _rasterize(L["model_segs"], ox=ox, oy=oy, res=res, nx=nx, ny=ny)
            s_grid = _rasterize(L["supp_segs"], ox=ox, oy=oy, res=res, nx=nx, ny=ny)
            comb = m_grid | s_grid
            if idx >= 1 and m_grid.any():
                # Union of last 3 layers covers standard support_top_z_distance even at 0.08 mm layer height
                under = np.zeros_like(m_grid)
                for pg in prev_grids[-3:]:
                    under |= pg
                under_dil = binary_dilation(under, structure=struct_dil)
                labeled, n_comp = label(m_grid, structure=struct_conn)
                for cid in range(1, n_comp + 1):
                    cmask = labeled == cid
                    n_px = int(cmask.sum())
                    if n_px < 3:
                        continue
                    if not (cmask & under_dil).any():
                        ys, xs = np.where(cmask)
                        floating_islands.append(
                            {
                                "layer": idx + 1,
                                "z_mm": round(float(L["z"]), 2),
                                "approx_area_mm2": round(n_px * res * res, 2),
                                "center_xy_mm": [round(float(xs.mean() * res + ox), 1), round(float(ys.mean() * res + oy), 1)],
                            }
                        )
            prev_grids.append(comb)
            if len(prev_grids) > 4:
                prev_grids.pop(0)

    total_e = sum(ext_by_category.values())
    model_e = ext_by_category.get("model", 0.0)
    supp_e = ext_by_category.get("support", 0.0)
    tower_e = ext_by_category.get("tower", 0.0)
    gap_e = sum(v for k, v in ext_by_type.items() if "gap" in k.lower())

    layer1_tools: dict[str, dict[str, float]] = {}
    if active_layers:
        for cat, tdict in active_layers[0]["by_tool_cat"].items():
            layer1_tools[cat] = {t: round(v, 2) for t, v in sorted(tdict.items())}

    log_hits = _scan_slicer_log(log_text) if log_text else []
    archive_info = inspect_project_3mf(project_3mf) if project_3mf is not None else None

    # Optional visual exports (real extruded toolpaths!)
    board_saved: str | None = None
    if board_out is not None and active_layers:
        board_out.parent.mkdir(parents=True, exist_ok=True)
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
            f"2. PROFILO FRONTALE XZ ({len(active_layers)} layer)",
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
            "prime_tower_pct": round(100.0 * tower_e / total_e, 2) if total_e > 0 else 0.0,
            "support_to_model_ratio_pct": round(100.0 * supp_e / model_e, 2) if model_e > 0 else 0.0,
            "gap_infill_pct": round(100.0 * gap_e / total_e, 2) if total_e > 0 else 0.0,
        },
        "layer1_tools": layer1_tools,
        "per_tool_feature_e_mm": {
            t: {k: round(v, 2) for k, v in sorted(d.items())}
            for t, d in sorted(ext_by_tool_type.items())
        },
        "sub_min_layer_blocks": sub_min_blocks,
        "floating_islands_count": len(floating_islands),
        "floating_islands": floating_islands[:20],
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
        description="Universal layer-by-layer forensic G-code & 3MF audit (floating islands, Z gaps, tower clearance, sub-min layers, Layer 1, visual toolpaths)",
    )
    p.add_argument("file", type=Path, help=".gcode, .gco, .gcode.3mf, or project .3mf")
    p.add_argument("--log", type=Path, default=None, help="optional slicer stdout/stderr log file")
    p.add_argument("--project-3mf", type=Path, default=None, help="optional source project .3mf for multi-object/paint checks")
    p.add_argument("--min-layer-mm", type=float, default=None, help="minimum safe layer height (defaults to 0.2 * active nozzle_mm)")
    p.add_argument("--grid-res-mm", type=float, default=0.35, help="raster resolution in mm for floating-island detection")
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
            grid_res_mm=args.grid_res_mm,
            board_out=args.board,
            macro_box=mbox,
            macro_out=args.macro_out,
        )
    )
