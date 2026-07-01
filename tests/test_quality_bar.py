"""The quality bar is the only non-trivial pure logic — test it directly.

It's what decides whether an agent run passed or gets escalated, so a bug here
silently ships bad output. No Claude Code spawn needed to exercise it.
"""

import json
from pathlib import Path

from outpost.capability import QualityBar


def test_missing_artifact_fails(tmp_path: Path):
    ok, reason = QualityBar(artifact_exists=True).check(tmp_path, "shortlist.json")
    assert not ok and "not written" in reason


def test_too_few_items_fails(tmp_path: Path):
    (tmp_path / "shortlist.json").write_text(json.dumps([{"a": 1}, {"b": 2}]))
    ok, reason = QualityBar(min_items=3).check(tmp_path, "shortlist.json")
    assert not ok and "need 3" in reason


def test_enough_items_passes(tmp_path: Path):
    (tmp_path / "shortlist.json").write_text(json.dumps([1, 2, 3, 4]))
    ok, reason = QualityBar(min_items=3).check(tmp_path, "shortlist.json")
    assert ok and reason == "ok"


def test_items_key_object_form(tmp_path: Path):
    (tmp_path / "out.json").write_text(json.dumps({"items": [1, 2, 3]}))
    ok, _ = QualityBar(min_items=3).check(tmp_path, "out.json")
    assert ok


def test_invalid_json_fails(tmp_path: Path):
    (tmp_path / "out.json").write_text("not json{")
    ok, reason = QualityBar(min_items=1).check(tmp_path, "out.json")
    assert not ok and "not valid JSON" in reason


if __name__ == "__main__":
    import sys, subprocess
    sys.exit(subprocess.call(["pytest", "-q", __file__]))
