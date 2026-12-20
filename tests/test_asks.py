"""An ask shows her thinking at once, however it was made. A spoken ask put her in her thinking pose the moment her ears
took it; a typed one showed the words in her bubble and she carried on as if nothing were asked until the answer
came, so a slow answer looked like no answer."""
from pathlib import Path

MAIN = (Path(__file__).resolve().parents[1] / "app" / "Sources" / "Iris" / "main.swift").read_text(encoding="utf-8")


def _block(start: str) -> str:
    b = MAIN[MAIN.index(start):]
    return b[:b.index("\n        }\n")]


def test_a_spoken_ask_shows_her_thinking():
    heard = _block("ears.onHeard")
    assert "body.awaitingAnswer()" in heard


def test_a_typed_ask_shows_her_thinking_once_it_is_queued():
    assert "self?.askTyped(text)" in _block("body.onAsk"), "her Ask box goes the one way a typed ask goes"
    typed = MAIN[MAIN.index("private func askTyped"):]
    typed = typed[:typed.index("\n    }\n")]
    queued = typed.index("ears.typed(text)")
    thinking = typed.index("awaitingAnswer()")
    assert queued < thinking, "only an ask that was queued puts her in her thinking pose"
    assert "guard let at" in typed[queued:thinking], "a typed ask that wasn't queued leaves her as she was"
    assert typed.index("untaken(at)") > thinking


def test_an_answer_tapped_in_her_bubble_goes_as_a_typed_ask():
    assert "body.bubble?.onAnswer = { [weak self] words in self?.askTyped(words) }" in MAIN
