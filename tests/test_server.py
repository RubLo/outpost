"""Server smoke test — boots the app and hits the read-only endpoints.

No Claude Code spawn: this proves the trigger service wires up and lists
capabilities. The actual run loop is proven by running `outpost run` for real.
Skipped cleanly if the optional serve deps aren't installed.
"""

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sse_starlette")

from fastapi.testclient import TestClient  # noqa: E402

from outpost.server import app  # noqa: E402


def test_capabilities_endpoint():
    client = TestClient(app)
    r = client.get("/capabilities")
    assert r.status_code == 200
    names = {c["name"] for c in r.json()}
    assert {"job-hunt", "trip-planner", "repo-triage"} <= names


def test_unknown_capability_404():
    client = TestClient(app)
    r = client.post("/run/does-not-exist", json={"input": "x"})
    assert r.status_code == 404


def test_unknown_session_404():
    client = TestClient(app)
    assert client.get("/sessions/nope").status_code == 404
