"""Her name as the recognizer mishears it, decided by the real HerName.swift.

Compiles app/Sources/Iris/HerName.swift and Config.swift with a tiny driver, with the settings registered in
memory under a name of its own, so nothing is written and your real app.iris.companion settings are never read.
"""
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app" / "Sources" / "Iris"

DRIVER = """
import Foundation
// argv: suite, the wake words ("-" for none set), then each line heard; prints what of each is for her, or "nil".
let a = Array(CommandLine.arguments.dropFirst())
let d = UserDefaults(suiteName: a[0])!
if a[1] != "-" { d.register(defaults: ["wakeWords": a[1].split(separator: ",").map(String.init)]) }
for line in a.dropFirst(2) { print(HerName.toHer(line, followUp: false) ?? "nil") }
"""


@pytest.fixture(scope="module")
def heard(tmp_path_factory):
    if shutil.which("swiftc") is None:
        pytest.skip("needs swiftc (macOS)")
    tmp = tmp_path_factory.mktemp("her-name")
    src = (APP / "Config.swift").read_text()
    assert src.count('suiteName: "app.iris.companion"') == 1
    (tmp / "Config.swift").write_text(src.replace('suiteName: "app.iris.companion"', "suiteName: CommandLine.arguments[1]"))
    (tmp / "HerName.swift").write_text((APP / "HerName.swift").read_text())
    (tmp / "main.swift").write_text(DRIVER)
    exe = tmp / "drive"
    subprocess.run(["swiftc", "-o", str(exe), str(tmp / "Config.swift"), str(tmp / "HerName.swift"),
                    str(tmp / "main.swift")], check=True, capture_output=True)

    def run(words, *lines):
        suite = f"app.iris.companion.test-{uuid.uuid4().hex}"
        out = subprocess.run([str(exe), suite, words, *lines], check=True, capture_output=True, text=True).stdout
        return out.splitlines()
    return run


def test_iris_misheard_counts_only_when_iris_is_a_wake_word(heard):
    # "Iris go …" comes out of the recognizer as "I'll go …"; with wakeWords nova it is only someone going for coffee
    assert heard("-", "I'll go get coffee", "I was come here") == ["go get coffee", "come here"]
    assert heard("nova", "I'll go get coffee", "I was come here", "hey nova come here") == ["nil", "nil", "come here"]
    assert heard("nova,iris", "I'll go get coffee") == ["go get coffee"]


def test_hey_friday_misheard_counts_only_when_friday_is_a_wake_word(heard):
    assert heard("friday", "hey frida what's my day", "I'll go get coffee") == ["what's my day", "nil"]
    assert heard("-", "hey frida what's my day") == ["nil"]


def test_hey_siri_is_left_to_siri(heard):
    # someone else's "Hey Siri" is usually for Siri (tools/sync_from_friday.py keeps that mishearing upstream's)
    assert heard("-", "Hey Siri, set a timer", "Hey Iris, come here") == ["nil", "come here"]
