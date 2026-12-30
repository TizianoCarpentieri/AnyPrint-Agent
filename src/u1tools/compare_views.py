"""Build a self-contained, offline visual comparison. Never infer camera calibration."""
from __future__ import annotations

import argparse
import base64
import json
import math
from pathlib import Path

from PIL import Image

from u1tools.iojson import emit


def _image(root: Path, source: dict | None) -> dict:
    if not isinstance(source, dict) or not isinstance(source.get("file"), str):
        raise ValueError("Each photo and reference needs a file.")
    path = root / source["file"]
    with Image.open(path) as im:
        width, height = im.size
        if im.format not in {"JPEG", "PNG"} or getattr(im, "is_animated", False):
            raise ValueError(f"Expected a still JPEG or PNG: {path}")
        mime = Image.MIME[im.format]
        exif = im.getexif()
        if exif.get(274, 1) != 1:
            raise ValueError(f"Normalize EXIF orientation before marking points: {path}")
        focal = exif.get_ifd(34665).get(37386) if 34665 in exif else exif.get(37386)
        im.load()
    # Coordinates are manual marks on the unmodified source, in image pixels.
    frame = source.get("frame", [width / 2, 0, height])
    if not isinstance(frame, list) or len(frame) != 3 or not all(
        type(v) in (float, int) and math.isfinite(v) for v in frame
    ) or not (0 <= frame[0] <= width and 0 <= frame[1] < frame[2] <= height):
        raise ValueError(f"Invalid frame [center_x, top, bottom]: {path}")
    return {
        "name": path.name, "width": width, "height": height, "frame": frame,
        "focal_mm": str(focal) if focal is not None else None,
        "data": f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii"),
    }


def build_report(manifest: Path, output: Path) -> dict:
    template = Path(__file__).with_suffix(".html")
    if output.suffix.lower() != ".html" or output.resolve() in {manifest.resolve(), template.resolve()}:
        raise ValueError("Choose a separate .html output.")
    spec = json.loads(manifest.read_text(encoding="utf-8-sig"))
    views = spec.get("views") if isinstance(spec, dict) else None
    if not isinstance(views, list) or not views:
        raise ValueError("Expected a non-empty list of views.")
    entries, summary = [], []
    for row in views:
        if not isinstance(row, dict) or not isinstance(row.get("label"), str) or not row["label"].strip():
            raise ValueError("Every view needs a label.")
        entry = {"label": row["label"], "note": str(row.get("note", ""))}
        for key in ("yaw", "reference_yaw"):
            angle = row.get(key, row.get("yaw", 0))
            if type(angle) not in (int, float) or not -180 <= angle <= 180:
                raise ValueError("Initial yaw must be in [-180, 180] degrees.")
            entry[key] = angle
        for key in ("photo", "reference"):
            entry[key] = _image(manifest.parent, row.get(key))
        marks = row.get("marks", [])
        if not isinstance(marks, list):
            raise ValueError("Expected a list of paired image points.")
        limits = [entry[key][axis] for key in ("photo", "reference") for axis in ("width", "height")]
        for mark in marks:
            if not isinstance(mark, list) or len(mark) != 5 or not isinstance(mark[0], str) or not all(
                type(v) in (float, int) and 0 <= v < limit for v, limit in zip(mark[1:], limits)
            ):
                raise ValueError("Expected [label, photo_x, photo_y, reference_x, reference_y] in bounds.")
        entry["marks"] = marks
        entries.append(entry)
        summary.append({"label": entry["label"], **{
            key: {k: v for k, v in entry[key].items() if k != "data"} for key in ("photo", "reference")
        }})
    payload = json.dumps({"title": str(spec.get("title", manifest.stem)), "views": entries},
                         allow_nan=False).replace("<", "\\u003c")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(template.read_text(encoding="utf-8").replace("<!--DATA-->", payload), encoding="utf-8")
    return {"ok": True, "tool": "u1-compare-views", "output": str(output), "views": summary,
            "warning": "Private report embeds the original photos. Manual framing only, not a 3D measurement."}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("-o", "--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        return emit(build_report(args.manifest, args.output))
    except (OSError, ValueError, Image.DecompressionBombError, OverflowError) as exc:
        return emit({"ok": False, "tool": "u1-compare-views", "error": str(exc)})
