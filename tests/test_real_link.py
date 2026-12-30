"""The agents' client against the real app's link, not a fake: `Iris --approval-check PORT DIR` serves the approval
routes on a scratch port, with a card that is never shown. Skipped where the app isn't built (cd app && swift build)."""
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents"))
import iris_mcp  # noqa: E402

BUILT = [p for p in (ROOT / "app" / ".build" / k / "Iris" for k in ("debug", "release")) if p.exists()]


@pytest.fixture
def her(tmp_path, monkeypatch):
    if not BUILT:
        pytest.skip("Iris isn't built here (cd app && swift build)")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    key = tmp_path / "link.key"
    key.write_text(secrets.token_hex(32))
    key.chmod(0o600)
    monkeypatch.setattr(iris_mcp, "KEY_FILE", key)
    monkeypatch.setattr(iris_mcp, "URL", f"http://127.0.0.1:{port}")
    app = max(BUILT, key=lambda p: p.stat().st_mtime)
    p = subprocess.Popen([str(app), "--approval-check", str(port), str(tmp_path)], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        assert p.stdout.readline().strip() == f"ready {port}"

        def click(word):
            p.stdin.write(word + "\n")
            p.stdin.flush()
            return p.stdout.readline().strip() == f"pressed {word}"

        yield click
    finally:
        p.kill()
        p.wait(timeout=5)


def ask(name):
    r = iris_mcp.call("/iris/ask", {"id": name, "text": f"run {name}", "title": "t", "until": time.time() + 600})
    assert r.get("ok") is True, r


def decisions():
    return iris_mcp.call("/iris/decisions", method="GET").get("decisions")


def test_the_app_accepts_a_signed_call_and_a_click_comes_back(her):
    ask("one")
    assert decisions() == []
    assert her("approve")
    assert decisions() == [{"id": "one", "choice": "approve"}]


def test_the_last_choice_on_a_card_stands(her):
    ask("one")
    assert her("approve") and her("waited") and her("reject")
    assert decisions() == [{"id": "one", "choice": "reject"}]


def test_a_click_on_a_replaced_card_does_not_answer_the_new_one(her):
    ask("one")
    ask("two")
    assert not her("approve one")
    assert decisions() == []
    assert her("approve two")
    assert decisions() == [{"id": "two", "choice": "approve"}]
