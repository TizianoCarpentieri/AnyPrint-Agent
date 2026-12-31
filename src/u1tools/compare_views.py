"""Build a self-contained, offline visual comparison. Never infer camera calibration."""
from __future__ import annotations

import argparse
import base64
import io
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image, ImageOps

from u1tools.iojson import emit

VALID_LANGS = ("it", "en")
_STANDALONE_JPEG_MARKERS = frozenset({0x01, 0xD0, 0xD1, 0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7})


def _strip_jpeg_metadata(raw: bytes) -> bytes | None:
    """Losslessly strip APP0-APP15 (EXIF/GPS/XMP/ICC/IPTC/thumbnails), COM, and post-EOI bytes."""
    n = len(raw)
    if n < 4 or raw[0] != 0xFF or raw[1] != 0xD8:
        return None
    out = bytearray(b"\xff\xd8")
    i = 2
    seen_sos = False
    while i < n:
        # Advance past 0xFF padding bytes before a marker.
        if raw[i] != 0xFF:
            return None
        while i < n and raw[i] == 0xFF:
            i += 1
        if i >= n:
            return None
        marker = raw[i]
        i += 1
        if marker == 0xD9:  # EOI
            out.extend(b"\xff\xd9")
            return bytes(out) if seen_sos else None
        if marker in _STANDALONE_JPEG_MARKERS:
            out.extend((0xFF, marker))
            continue
        if i + 2 > n:
            return None
        seg_len = (raw[i] << 8) | raw[i + 1]
        if seg_len < 2 or i + seg_len > n:
            return None
        seg_end = i + seg_len
        if marker == 0xDA:  # SOS header + entropy-coded scan
            seen_sos = True
            out.extend((0xFF, marker))
            out.extend(raw[i:seg_end])
            j = seg_end
            while j < n:
                ff = raw.find(b"\xff", j)
                if ff == -1 or ff + 1 >= n:
                    return None
                k = ff + 1
                while k < n and raw[k] == 0xFF:
                    k += 1
                if k >= n:
                    return None
                nxt = raw[k]
                if nxt == 0x00 or 0xD0 <= nxt <= 0xD7:
                    j = k + 1
                    continue
                out.extend(raw[seg_end:ff])
                i = ff
                break
            else:
                return None
            continue
        # Strip APP0..APP15 (0xE0..0xEF) and COM (0xFE); keep quantization/Huffman/SOF/DRI tables.
        if not (0xE0 <= marker <= 0xEF or marker == 0xFE):
            out.extend((0xFF, marker))
            out.extend(raw[i:seg_end])
        i = seg_end
    return None


def _safe_focal_mm(exif: Image.Exif) -> str | None:
    try:
        raw_focal = exif.get_ifd(34665).get(37386) if 34665 in exif else exif.get(37386)
        if raw_focal is None:
            return None
        val = float(raw_focal)
        if not (math.isfinite(val) and val > 0):
            return None
        return f"{round(val, 2):g}"
    except (TypeError, ValueError, ZeroDivisionError, OverflowError):
        return None


def _encode_private_image(im: Image.Image, path: Path, source_format: str, *, transposed: bool, resized: bool) -> tuple[str, bytes]:
    """Encode an image with zero EXIF/GPS/ICC/comments, avoiding 5x PNG bloat on JPEG photos."""
    has_alpha = "A" in im.getbands() or "transparency" in im.info
    if source_format == "JPEG" and not has_alpha and not transposed and not resized and im.mode in {"RGB", "L"}:
        raw_file = path.read_bytes()
        stripped = _strip_jpeg_metadata(raw_file)
        if stripped is not None:
            try:
                with Image.open(io.BytesIO(stripped)) as check:
                    check.load()
                    if (
                        not check.getexif()
                        and check.size == im.size
                        and check.convert("RGBA").tobytes() == im.convert("RGBA").tobytes()
                    ):
                        return "image/jpeg", stripped
            except Exception:
                pass
    pixels = im.convert("RGBA" if has_alpha else "RGB")
    pixels.info.clear()
    buffer = io.BytesIO()
    if source_format == "JPEG" and not has_alpha and (resized or transposed):
        pixels.save(buffer, format="JPEG", quality=92, optimize=True)
        return "image/jpeg", buffer.getvalue()
    pixels.save(buffer, format="PNG")
    return "image/png", buffer.getvalue()


def _image(
    root: Path,
    source: dict | None,
    embed_originals: bool,
    *,
    auto_orient: bool = False,
    max_dim: int | None = None,
    has_marks: bool = False,
) -> tuple[dict, tuple[float, float]]:
    if not isinstance(source, dict) or not isinstance(source.get("file"), str):
        raise ValueError("Each photo and reference needs a file.")
    relative = Path(source["file"])
    if relative.anchor or ".." in relative.parts:
        raise ValueError("Use a relative image path inside the manifest directory.")
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Expected a local image inside the manifest directory.")
    has_manual_frame = "frame" in source and source["frame"] is not None
    with Image.open(path) as im:
        source_format = im.format
        if source_format not in {"JPEG", "PNG"} or getattr(im, "is_animated", False):
            raise ValueError(f"Expected a still JPEG or PNG: {path}")
        exif = im.getexif()
        orientation = exif.get(274, 1)
        transposed = False
        if orientation != 1:
            if not auto_orient:
                hint = (
                    " Pass --auto-orient when no manual frame/marks are present."
                    if not (has_manual_frame or has_marks)
                    else ""
                )
                raise ValueError(f"Normalize EXIF orientation before marking points: {path}.{hint}")
            if has_manual_frame or has_marks:
                raise ValueError(
                    f"Cannot --auto-orient image with manual frame or marks (orientation={orientation}): {path}. "
                    "Normalize EXIF orientation before marking pixel coordinates."
                )
            if embed_originals:
                raise ValueError(
                    f"Cannot combine --auto-orient and --embed-originals on rotated EXIF image: {path}."
                )
            im = ImageOps.exif_transpose(im)
            transposed = True
        im.load()
        orig_w, orig_h = im.size
        width, height = orig_w, orig_h
        resized = False
        sx, sy = 1.0, 1.0
        if max_dim is not None and not embed_originals and max(width, height) > max_dim:
            scale = max_dim / float(max(width, height))
            new_w = max(1, int(round(width * scale)))
            new_h = max(1, int(round(height * scale)))
            im = im.resize((new_w, new_h), Image.Resampling.LANCZOS)
            sx, sy = new_w / float(orig_w), new_h / float(orig_h)
            width, height = new_w, new_h
            resized = True

        focal = None
        if embed_originals:
            mime = Image.MIME[source_format]
            focal = _safe_focal_mm(exif)
            raw = path.read_bytes()
        else:
            mime, raw = _encode_private_image(im, path, source_format, transposed=transposed, resized=resized)

    # Validate manual frame in original source pixel coordinates, then scale if resized.
    raw_frame = source.get("frame")
    if raw_frame is None:
        frame = [width / 2, 0, height]
    else:
        if (
            not isinstance(raw_frame, list)
            or len(raw_frame) != 3
            or not all(type(v) in (float, int) and math.isfinite(v) for v in raw_frame)
            or not (0 <= raw_frame[0] <= orig_w and 0 <= raw_frame[1] < raw_frame[2] <= orig_h)
        ):
            raise ValueError(f"Invalid frame [center_x, top, bottom]: {path}")
        if resized:
            frame = [round(raw_frame[0] * sx, 2), round(raw_frame[1] * sy, 2), round(raw_frame[2] * sy, 2)]
        else:
            frame = list(raw_frame)

    record = {
        "name": path.name if embed_originals else "",
        "width": width,
        "height": height,
        "frame": frame,
        "focal_mm": focal,
        "data": f"data:{mime};base64," + base64.b64encode(raw).decode("ascii"),
    }
    if resized:
        record["scaled_from"] = [orig_w, orig_h]
    if transposed:
        record["auto_oriented"] = True
    return record, (sx, sy)


def build_report(
    manifest: Path,
    output: Path,
    *,
    embed_originals: bool = False,
    auto_orient: bool = False,
    max_dim: int | None = None,
    lang: str | None = None,
) -> dict:
    template = Path(__file__).with_suffix(".html")
    if output.suffix.lower() != ".html" or output.resolve() in {manifest.resolve(), template.resolve()}:
        raise ValueError("Choose a separate .html output.")
    if max_dim is not None and (type(max_dim) is not int or max_dim < 64):
        raise ValueError("--max-dim must be an integer >= 64.")
    root = manifest.resolve().parent
    spec = json.loads(manifest.read_text(encoding="utf-8-sig"))
    views = spec.get("views") if isinstance(spec, dict) else None
    if not isinstance(views, list) or not views:
        raise ValueError("Expected a non-empty list of views.")

    effective_lang = (lang or spec.get("lang") or "it").strip().lower()
    if effective_lang not in VALID_LANGS:
        raise ValueError(f"Unsupported language '{effective_lang}'; expected one of {VALID_LANGS}.")

    raw_title = spec.get("title")
    if raw_title is None:
        title = "Photo comparison" if effective_lang == "en" else "Confronto"
    elif isinstance(raw_title, str):
        title = raw_title.strip() or ("Photo comparison" if effective_lang == "en" else "Confronto")
    else:
        raise ValueError("Manifest title must be a string or null.")

    entries, summary = [], []
    for row in views:
        if not isinstance(row, dict) or not isinstance(row.get("label"), str) or not row["label"].strip():
            raise ValueError("Every view needs a label.")
        raw_note = row.get("note")
        if raw_note is None:
            note = ""
        elif isinstance(raw_note, str):
            note = raw_note
        else:
            raise ValueError("View note must be a string or null.")
        entry: dict = {"label": row["label"], "note": note}
        for key in ("yaw", "reference_yaw"):
            angle = row.get(key, row.get("yaw", 0))
            if type(angle) not in (int, float) or not -180 <= angle <= 180:
                raise ValueError("Initial yaw must be in [-180, 180] degrees.")
            entry[key] = angle
        marks = row.get("marks", [])
        if marks is None:
            marks = []
        if not isinstance(marks, list):
            raise ValueError("Expected a list of paired image points.")

        scales: dict[str, tuple[float, float]] = {}
        orig_limits: list[int] = []
        for key in ("photo", "reference"):
            rec, sc = _image(
                root,
                row.get(key),
                embed_originals,
                auto_orient=auto_orient,
                max_dim=max_dim,
                has_marks=bool(marks),
            )
            entry[key] = rec
            scales[key] = sc
            orig_w, orig_h = rec.get("scaled_from", [rec["width"], rec["height"]])
            orig_limits.extend([orig_w, orig_h])

        scaled_marks = []
        px_sx, px_sy = scales["photo"]
        rf_sx, rf_sy = scales["reference"]
        for mark in marks:
            if not isinstance(mark, list) or len(mark) != 5 or not isinstance(mark[0], str) or not all(
                type(v) in (float, int) and math.isfinite(v) and 0 <= v < limit
                for v, limit in zip(mark[1:], orig_limits)
            ):
                raise ValueError("Expected [label, photo_x, photo_y, reference_x, reference_y] in bounds.")
            if (px_sx, px_sy, rf_sx, rf_sy) != (1.0, 1.0, 1.0, 1.0):
                scaled_marks.append([
                    mark[0],
                    round(mark[1] * px_sx, 2),
                    round(mark[2] * px_sy, 2),
                    round(mark[3] * rf_sx, 2),
                    round(mark[4] * rf_sy, 2),
                ])
            else:
                scaled_marks.append(mark)
        entry["marks"] = scaled_marks
        entries.append(entry)
        summary.append({
            "label": entry["label"],
            **{key: {k: v for k, v in entry[key].items() if k != "data"} for key in ("photo", "reference")},
        })

    payload = json.dumps(
        {"title": title, "lang": effective_lang, "views": entries},
        allow_nan=False,
    ).replace("<", "\\u003c")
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
    return {
        "ok": True,
        "tool": "u1-compare-views",
        "output": str(output),
        "lang": effective_lang,
        "views": summary,
        "bytes": size,
        "embed_originals": embed_originals,
        "auto_orient": auto_orient,
        "max_dim": max_dim,
        "warning": (
            "Private report includes original files and metadata."
            if embed_originals
            else "Private report includes embedded images without source metadata."
        ) + " Keep out of publish packs. Manual framing only, not a 3D measurement.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("-o", "--output", required=True, type=Path)
    parser.add_argument(
        "--embed-originals",
        action="store_true",
        help="Include exact source files, names and metadata in the private HTML.",
    )
    parser.add_argument(
        "--auto-orient",
        action="store_true",
        help="Apply EXIF orientation automatically when no manual frame or marks are present.",
    )
    parser.add_argument(
        "--max-dim",
        type=int,
        default=None,
        help="Optional max image dimension in pixels (e.g. 2048) to keep multi-photo HTML reports compact.",
    )
    parser.add_argument(
        "--lang",
        choices=VALID_LANGS,
        default=None,
        help="Report UI language (it or en; defaults to manifest lang or it).",
    )
    args = parser.parse_args(argv)
    try:
        return emit(
            build_report(
                args.manifest,
                args.output,
                embed_originals=args.embed_originals,
                auto_orient=args.auto_orient,
                max_dim=args.max_dim,
                lang=args.lang,
            )
        )
    except (OSError, ValueError, Image.DecompressionBombError, OverflowError) as exc:
        return emit({"ok": False, "tool": "u1-compare-views", "error": str(exc)})
