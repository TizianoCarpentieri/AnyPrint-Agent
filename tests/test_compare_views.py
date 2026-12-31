import base64
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from u1tools.cli import main
from u1tools.compare_views import build_report


def _case(tmp_path: Path):
    original = tmp_path / "source.jpg"
    reference = tmp_path / "view.png"
    Image.new("RGB", (18, 30), "red").save(original)
    Image.new("RGBA", (18, 32), "white").save(reference)
    row = {"label": "Fronte </script><script>1</script>", "photo": {"file": original.name},
           "reference": {"file": reference.name, "frame": [8, 1, 24]}}
    return tmp_path / "map.json", tmp_path / "report.html", row


def test_local_comparison_cli(tmp_path, capsys):
    spec, output, row = _case(tmp_path)
    row["marks"] = [["Center", 9, 15, 9, 16]]
    spec.write_text(json.dumps({"views": [row, {**row, "label": "Second", "yaw": -104, "reference_yaw": -60}]}))
    assert main(["compare-views", str(spec), "-o", str(output)]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] and len(data["views"]) == 2
    assert data["views"][0]["photo"]["frame"] == [9, 0, 30]
    assert data["views"][0]["reference"]["frame"] == [8, 1, 24]
    assert "data" not in data["views"][0]["photo"]
    report = output.read_text(encoding="utf-8")
    assert str(tmp_path) not in report and "<script>1</script>" not in report
    assert "connect-src 'none'" in report
    payload = json.loads(report.split('id="data" type="application/json">')[1].split("</script>")[0])
    assert payload["views"][0]["label"] == row["label"]
    assert payload["views"][1]["yaw"] == -104
    assert payload["views"][1]["reference_yaw"] == -60
    assert payload["views"][0]["reference_yaw"] == 0
    assert payload["views"][0]["marks"] == row["marks"]
    for key in ("photo", "reference"):
        data_url = payload["views"][0][key]["data"]
        with Image.open(io.BytesIO(base64.b64decode(data_url.split(",")[1]))) as actual:
            with Image.open(tmp_path / row[key]["file"]) as source:
                assert actual.convert("RGBA").tobytes() == source.convert("RGBA").tobytes()
    assert data["bytes"] == output.stat().st_size
    assert not data["embed_originals"]


def test_private_by_default_and_explicit_originals(tmp_path):
    spec, output, row = _case(tmp_path)
    image = tmp_path / row["photo"]["file"]
    exif = Image.Exif()
    exif[315] = "Private Author"
    Image.new("RGB", (18, 30), "red").save(image, exif=exif)
    spec.write_text(json.dumps({"views": [row]}))

    def embedded():
        html = output.read_text(encoding="utf-8")
        payload = json.loads(html.split('id="data" type="application/json">')[1].split("</script>")[0])
        return base64.b64decode(payload["views"][0]["photo"]["data"].split(",")[1])

    build_report(spec, output)
    assert image.name not in output.read_text(encoding="utf-8")
    assert b"Private Author" not in embedded()
    assert not Image.open(io.BytesIO(embedded())).getexif()
    assert main(["compare-views", str(spec), "-o", str(output), "--embed-originals"]) == 0
    assert embedded() == image.read_bytes()


def test_reject_outside_image_and_unrotated_exif(tmp_path):
    spec, output, row = _case(tmp_path)
    row["photo"]["file"] = str(tmp_path / "source.jpg")
    spec.write_text(json.dumps({"views": [row]}))
    with pytest.raises(ValueError, match="relative"):
        build_report(spec, output)
    row["photo"]["file"] = "source.jpg"
    spec.write_text(json.dumps({"views": [row]}))
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (18, 30)).save(tmp_path / "source.jpg", exif=exif)
    with pytest.raises(ValueError, match="orientation"):
        build_report(spec, output)
    assert not output.exists()


def test_skill_example_runs_offline_with_launcher(tmp_path):
    root = Path(__file__).resolve().parents[1]
    skill = (root / "skills/image-to-3d/SKILL.md").read_text(encoding="utf-8")
    spec = json.loads(skill.split("```json", 1)[1].split("```", 1)[0])
    for key in ("photo", "reference"):
        Image.new("RGB", (1000, 1000)).save(tmp_path / spec["views"][0][key]["file"])
    (tmp_path / "viste.json").write_text(json.dumps(spec))
    args = next(line.split("scripts/u1 ")[1].split() for line in skill.splitlines()
                if line.startswith("python scripts/u1 compare-views "))
    result = subprocess.run([sys.executable, str(root / "scripts/u1"), *args], cwd=tmp_path,
                            text=True, capture_output=True, check=True)
    data = json.loads(result.stdout)
    assert data["ok"] and not data["embed_originals"]
    assert (tmp_path / data["output"]).is_file()
    assert Path(data["output"]).parts[0] == "artifacts"


@pytest.mark.parametrize("invalid", [
    {"yaw": 190}, {"reference_yaw": -181}, {"photo": {"file": "missing.jpg"}}, {"reference": {}},
    {"photo": {"file": "source.jpg", "frame": [9, 25, 21]}}, {"label": ""},
    {"marks": [["Off the image", 1, 4, 18, 30]]}, {"marks": [["Missing", 2, 3]]},
])
def test_bad_input_preserves_report(tmp_path, invalid, capsys):
    spec, output, row = _case(tmp_path)
    spec.write_text(json.dumps({"views": [row, {**row, **invalid}]}))
    output.write_text("existing")
    assert main(["compare-views", str(spec), "-o", str(output)]) == 1
    assert not json.loads(capsys.readouterr().out)["ok"]
    assert output.read_text() == "existing"


def test_invalid_manifest_or_destination(tmp_path):
    spec, output, row = _case(tmp_path)
    spec.write_text(json.dumps({"views": []}))
    with pytest.raises(ValueError, match="views"):
        build_report(spec, output)
    spec.write_text(json.dumps({"views": [row]}))
    with pytest.raises(ValueError, match="html"):
        build_report(spec, tmp_path / "source.jpg")
