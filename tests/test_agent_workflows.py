"""Check the agent entry points against the actual CLI, without downloads or GPU."""
import json
from pathlib import Path

import pytest

from u1tools import routing
from u1tools.cli import main

ROOT = Path(__file__).resolve().parents[1]


def test_index_covers_skills_and_direct_commands(capsys):
    index = (ROOT / "PROJECT_INDEX.md").read_text(encoding="utf-8")
    for path in (ROOT / "skills").glob("*/SKILL.md"):
        assert f"({path.relative_to(ROOT).as_posix()})" in index
    assert main(["--help"]) == 0
    help_text = capsys.readouterr().out
    for cmd in ("compare-views", "publish-pack"):
        assert f"u1 {cmd} " in help_text
        assert f"u1 {cmd}" in index
        assert cmd not in routing.SKILLS
        with pytest.raises(SystemExit) as exc:
            main([cmd, "--help"])
        assert exc.value.code == 0


@pytest.mark.parametrize("engine,views,tier,skill", [
    ("trellis2", 3, "ai3d_local_multiview", "image-to-3d"),
    ("pixal3d", 1, "ai3d_local_pixal3d", "image-to-3d"),
    ("pixal3d-mv", 4, "ai3d_local_pixal3d_mv", "image-to-3d"),
    ("direct3d", 1, "ai3d_local_direct3d", "image-to-3d"),
    ("rodin-mcp", 3, "ai3d_rodin_mcp", "rodin-mcp"),
    ("fal-meshy", 1, "ai3d_cloud", "image-to-3d"),
])
def test_photo_engine_routes(monkeypatch, capsys, engine, views, tier, skill):
    status = {"tiers": {"core": True, tier: True},
              "profile": {"configured": True, "autonomy_level": 0}}
    monkeypatch.setattr(routing, "collect", lambda: status)
    assert main(["route", "photo", "--views", str(views), "--engine", engine]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["ready"] and result["required_tier"] == tier
    assert result["skill"] == f"skills/{skill}/SKILL.md"
    assert not result["automatic_fallback"]
    assert result["paid_cloud"] == (engine in {"rodin-mcp", "fal-meshy"})
    assert not any(action["blocking"] for action in result["missing_actions"])


@pytest.mark.parametrize("engine,views", [("pixal3d", 1), ("direct3d", 1), ("pixal3d-mv", 3)])
def test_missing_engine_does_not_suggest_unrelated_download(engine, views):
    status = {"tiers": {"core": True, "ai3d_local_multiview": True},
              "profile": {"configured": True, "autonomy_level": 0}}
    result = routing.route("photo", status, views=views, engine=engine)
    assert not result["ready"]
    assert "u1 doctor" in result["setup"]
    assert "setup-pack ai3d-local" not in json.dumps(result)
    assert any(action["blocking"] for action in result["missing_actions"])
