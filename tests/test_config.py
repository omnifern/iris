"""Her settings read the way people write them with `defaults write`.

Compiles the real app/Sources/Iris/Config.swift with a tiny driver, with its settings registered in memory
under a name of its own, so nothing is written and your real app.iris.companion settings are never read.
"""
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app" / "Sources" / "Iris"

DRIVER = """
import Foundation
// What the settings hold, registered in memory only: nothing is written to disk.
let args = Array(CommandLine.arguments.dropFirst(2))
let d = UserDefaults(suiteName: CommandLine.arguments[1])!
if args.first == "-string" { d.register(defaults: ["wakeWords": args[1]]) }
if args.first == "-array" { d.register(defaults: ["wakeWords": Array(args.dropFirst())]) }
print(Config.wakeWords.joined(separator: ","))
"""


@pytest.mark.skipif(shutil.which("swiftc") is None, reason="needs swiftc (macOS)")
def test_a_wake_word_written_as_a_plain_string_or_with_spaces_is_still_hers(tmp_path):
    suite = f"app.iris.companion.test-{uuid.uuid4().hex}"
    src = (APP / "Config.swift").read_text()
    assert src.count('suiteName: "app.iris.companion"') == 1
    (tmp_path / "Config.swift").write_text(src.replace('suiteName: "app.iris.companion"', "suiteName: CommandLine.arguments[1]"))
    (tmp_path / "main.swift").write_text(DRIVER)
    exe = tmp_path / "drive"
    subprocess.run(["swiftc", "-o", str(exe), str(tmp_path / "Config.swift"), str(tmp_path / "main.swift")],
                   check=True, capture_output=True)

    def words(*setting):
        return subprocess.run([str(exe), suite, *setting], check=True, capture_output=True, text=True).stdout.strip()

    assert words("-string", "nova") == "nova"                        # defaults write … wakeWords nova
    assert words("-array", " Nova ", "Hey Nova", "") == "nova,hey nova"
    assert words("-array", "  ") == "iris"
    assert words() == "iris"
