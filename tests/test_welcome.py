"""What she tells a new user about talking to her matches how her ears start: closed until a press (Ears.handsFree
is off by default), so "say 'Iris, …'" alone would have them talking to a closed microphone."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRESS = "⌃⌥⇧Space"


def _line(path, has):
    lines = [ln for ln in (ROOT / path).read_text().splitlines() if has in ln]
    assert len(lines) == 1, (path, has, lines)
    return lines[0]


def test_the_welcome_says_to_press_to_talk():
    assert PRESS in _line("app/Sources/Iris/Welcome.swift", "Microphone and Speech Recognition:")


def test_the_permission_tables_say_the_microphone_opens_on_a_press():
    assert PRESS in _line("README.md", "| Microphone + Speech Recognition |")
    assert PRESS in _line("docs/PERMISSIONS.md", "| **Microphone** |")


def test_iris_listen_says_what_reaches_it():
    assert PRESS in _line("README.md", "| `iris_listen` |")


def test_hands_free_starting_off_is_still_the_default():
    # if this changes, so does what the three places above tell people
    ears = (ROOT / "app/Sources/Iris/Ears.swift").read_text()
    assert re.search(r"static var handsFree: Bool \{[^}]*\?\? false \}", ears)


def test_what_agents_and_scripts_are_told_says_the_press_too():
    for path, has in [("agents/iris_mcp.py", '"Wait for what the person says to Iris'), ("agents/iris_cli.py", "iris listen [seconds]"),
                      ("docs/API.md", "| `POST /ears/next` |"), ("agents/voice_loop.py", 'print(f"Listening')]:
        assert PRESS in _line(path, has), path
