import json
from pathlib import Path

from app.export_openapi import main, render


def test_render_is_stable_json_with_the_entity_paths() -> None:
    document = json.loads(render())
    assert "/establishments/{establishment_id}/teachers" in document["paths"]
    assert "Problem" in document["components"]["schemas"]
    assert render() == render()


def test_main_writes_the_file(tmp_path: Path) -> None:
    target = tmp_path / "openapi.json"
    assert main([str(target)]) == 0
    assert target.read_text(encoding="utf-8") == render()
    assert main([]) == 2
