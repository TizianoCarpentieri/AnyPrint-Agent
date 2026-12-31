"""Build a self-contained, offline visual comparison. Never infer camera calibration."""
from __future__ import annotations

import argparse
import base64
import io
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image

from u1tools.iojson import emit


def _image(root: Path, source: dict | None, embed_originals: bool) -> dict:
    if not isinstance(source, dict) or not isinstance(source.get("file"), str):
        raise ValueError("Each photo and reference needs a file.")
    relative = Path(source["file"])
    if relative.anchor or ".." in relative.parts:
        raise ValueError("Use a relative image path inside the manifest directory.")
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Expected a local image inside the manifest directory.")
    with Image.open(path) as im:
        width, height = im.size
        if im.format not in {"JPEG", "PNG"} or getattr(im, "is_animated", False):
            raise ValueError(f"Expected a still JPEG or PNG: {path}")
        exif = im.getexif()
        if exif.get(274, 1) != 1:
            raise ValueError(f"Normalize EXIF orientation before marking points: {path}")
        im.load()
        focal = None
        if embed_originals:
            mime = Image.MIME[im.format]
            focal = exif.get_ifd(34665).get(37386) if 34665 in exif else exif.get(37386)
            raw = path.read_bytes()
        else:
            # Keep pixel coordinates and alpha, discard EXIF, comments and other source metadata.
            pixels = im.convert("RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB")
            pixels.info.clear()
            buffer = io.BytesIO()
            pixels.save(buffer, format="PNG")
            mime, raw = "image/png", buffer.getvalue()
    # Coordinates are manual marks on the unmodified source, in image pixels.
    frame = source.get("frame", [width / 2, 0, height])
    if not isinstance(frame, list) or len(frame) != 3 or not all(
        type(v) in (float, int) and math.isfinite(v) for v in frame
    ) or not (0 <= frame[0] <= width and 0 <= frame[1] < frame[2] <= height):
        raise ValueError(f"Invalid frame [center_x, top, bottom]: {path}")
    return {
        "name": path.name if embed_originals else "", "width": width, "height": height, "frame": frame,
        "focal_mm": str(focal) if focal is not None else None,
        "data": f"data:{mime};base64," + base64.b64encode(raw).decode("ascii"),
    }


def build_report(manifest: Path, output: Path, *, embed_originals: bool = False) -> dict:
    template = Path(__file__).with_suffix(".html")
    if output.suffix.lower() != ".html" or output.resolve() in {manifest.resolve(), template.resolve()}:
        raise ValueError("Choose a separate .html output.")
    root = manifest.resolve().parent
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
            entry[key] = _image(root, row.get(key), embed_originals)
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
    payload = json.dumps({"title": str(spec.get("title", "Confronto")), "views": entries},
                         allow_nan=False).replace("<", "\\u003c")
    output.parent.mkdir(parents=True, exist_ok=True)
    html = template.read_text(encoding="utf-8").replace("<!--DATA-->", payload)
    # Replace atomically so a failed write cannot truncate an earlier report.
    with NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        pending = Path(tmp.name)
    try:
        size = pending.write_bytes(html.encode("utf-8"))
        pending.replace(output)
    finally:
        pending.unlink(missing_ok=True)
    return {"ok": True, "tool": "u1-compare-views", "output": str(output), "views": summary,
            "bytes": size, "embed_originals": embed_originals,
            "warning": ("Private report includes original files and metadata." if embed_originals else
                        "Private report includes full images without source metadata.") +
                       " Keep out of publish packs. Manual framing only, not a 3D measurement."}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("-o", "--output", required=True, type=Path)
    parser.add_argument("--embed-originals", action="store_true",
                        help="Include exact source files, names and metadata in the private HTML.")
    args = parser.parse_args(argv)
    try:
        return emit(build_report(args.manifest, args.output, embed_originals=args.embed_originals))
    except (OSError, ValueError, Image.DecompressionBombError, OverflowError) as exc:
        return emit({"ok": False, "tool": "u1-compare-views", "error": str(exc)})
