"""Her ears never install a tap they can't have. With no microphone attached the input node can report a sample
rate and no channels, and installTap on that raises an Objective-C exception Swift can't catch: she crashed at
launch and launchd restarted her every few seconds. Now that's "no_microphone" and she retries, alive."""
from pathlib import Path

EARS = (Path(__file__).resolve().parents[1] / "app" / "Sources" / "Iris" / "Ears.swift").read_text(encoding="utf-8")


def test_no_tap_without_input_channels():
    begin = EARS[EARS.index("private func begin()"):]
    begin = begin[:begin.index("input.installTap(")]
    assert "guard fmt.sampleRate > 0, fmt.channelCount > 0 else" in begin, "a format with no channels must not reach installTap"
    # the tap takes the hardware's own input format, so its rate matches by construction (a 96 kHz USB mic was
    # refused when the engine's output format disagreed on the rate); the output format only with voice processing
    # on, and only one her ears can read
    assert "let fmt = processed ? input.outputFormat(forBus: 0) : input.inputFormat(forBus: 0)" in begin
    assert "processed = SharedAudio.usable(input.outputFormat(forBus: 0))" in begin
    assert 'problem = "no_microphone"; watchMic(); retry(); return' in begin


def test_voice_processing_is_off_unless_turned_on_and_falls_back_to_the_plain_microphone():
    shared = (Path(__file__).resolve().parents[1] / "app" / "Sources" / "Iris" / "SharedAudio.swift").read_text(encoding="utf-8")
    assert 'static let wantedKey = "voiceProcessing"' in shared
    assert "UserDefaults.standard.object(forKey: wantedKey) as? Bool ?? false" in shared
    begin = EARS[EARS.index("private func begin()"):]
    begin = begin[:begin.index("input.installTap(")]
    # asked for, not failed before, and a microphone present; anything that goes wrong is the plain microphone
    assert "if SharedAudio.wanted, !SharedAudio.failedWithProcessing, input.inputFormat(forBus: 0).channelCount > 0 {" in begin
    assert begin.count("try? input.setVoiceProcessingEnabled(false)") >= 3
    assert "SharedAudio.processing = processed" in begin


def test_a_hung_microphone_never_freezes_her():
    # the mic is asked first on a background thread by a throwaway engine, held alive while it's read
    probe = EARS[EARS.index("private func whenMicAnswers"):]
    probe = probe[:probe.index("\n    }\n")]
    assert "DispatchQueue.global" in probe and "withExtendedLifetime(probe)" in probe
    assert 'problem = "microphone_not_answering"' in probe


def test_the_recognizer_gets_mono_when_the_microphone_has_more_than_two_channels():
    # with voice processing on the microphone arrives as four identical channels; her gate reads the first, and the
    # recognizer was being handed all four
    shared = (Path(__file__).resolve().parents[1] / "app" / "Sources" / "Iris" / "SharedAudio.swift").read_text(encoding="utf-8")
    assert "static func forRecognizer(_ buf: AVAudioPCMBuffer) -> AVAudioPCMBuffer?" in shared
    assert "guard buf.format.channelCount > 2" in shared
    assert "let heard = SharedAudio.forRecognizer(buf) ?? buf" in EARS and "req?.append(heard)" in EARS


def test_echo_cancelling_is_a_menu_switch_that_restarts_her_ears():
    src = Path(__file__).resolve().parents[1] / "app" / "Sources" / "Iris"
    menu = (src / "Menu.swift").read_text(encoding="utf-8")
    assert "UserDefaults.standard.set(!SharedAudio.wanted, forKey: SharedAudio.wantedKey)" in menu
    assert '"Echo Cancelling (Trial)"' in (src / "BodyAgent.swift").read_text(encoding="utf-8")
    assert "func voiceProcessingChanged()" in EARS


def test_hands_free_off_keeps_the_microphone_closed_until_a_press():
    # off until the person turns it on: one open microphone can't tell their voice from a call's or the TV's
    assert 'static var handsFree: Bool { UserDefaults.standard.object(forKey: handsFreeKey) as? Bool ?? false }' in EARS
    assert "private var wanted: Bool { offUntil <= Date() && (Ears.handsFree || pressing) }" in EARS
    # the one place the engine opens refuses when it isn't wanted, whoever called it and however late the mic answered
    begin = EARS[EARS.index("private func begin()"):]
    assert begin.index("guard wanted, !running else { return }") < 80
    mute = EARS[EARS.index("func mute("):]
    assert "let listen = listen && Ears.handsFree" in mute[:700]
    # one ask a press, and closing stops the engine, so macOS's microphone light goes out
    assert "if pressing { conversationUntil = .distantPast; pressTook = true }" in EARS
    close = EARS[EARS.index("private func closeMic()"):]
    assert "engine.inputNode.removeTap(onBus: 0)" in close[:500] and "engine.stop()" in close[:500]


def test_hands_free_is_a_menu_switch_and_a_closed_microphone_is_not_a_fault():
    src = Path(__file__).resolve().parents[1] / "app" / "Sources" / "Iris"
    how = (src / "HowIris.swift").read_text(encoding="utf-8")
    assert '"Hands-Free (Always Listen for Her Name)"' in how
    assert 'return "Ears: microphone closed; ⌃⌥⇧Space to talk"' in how
    main = (src / "main.swift").read_text(encoding="utf-8")
    assert 'case "hands_free_off": self.ears.setHandsFree(false)' in main


def test_a_press_that_heard_nothing_says_so_and_drops_the_listening_pose():
    end = EARS[EARS.index("private func endPress("):][:700]
    # an ask that was taken ends her pose when it is delivered; every other end drops it here
    assert end.index("guard !pressTook") < end.index("self.onDone?()")
    assert "if let saying { self.onCantHear?(saying) }" in end
    assert 'private static let nothingHeard = "I didn\'t hear anything. Press ⌃⌥⇧Space to try again."' in EARS
    # both places a press runs out of time say it; pressing again, or "not now", doesn't
    assert EARS.count("endPress(saying: Ears.nothingHeard)") == 2
    assert EARS.count("pressTook = false") == 2      # as declared, and at each press


def test_a_press_that_ends_while_the_microphone_restarts_leaves_it_closed():
    """A restart (the default input changed, echo cancelling switched) waits for the mic to answer before it touches
    the engine. It used to stop the old engine only if her ears were still wanted by then, and closeMic() skips an
    engine that isn't `running`, so a press that ended in between left the microphone on. Now the old engine is
    stopped when the mic answers, whatever happened meanwhile, and begin() decides whether to open a new one."""
    restart = EARS[EARS.index("private func restartEngine("):]
    restart = restart[:restart.index("\n    }\n")]
    assert "oldEngineOn = true" in restart and "running = false" in restart
    assert "whenMicAnswers { [weak self] in self?.begin() }" in restart
    assert "self.wanted" not in restart
    probe = EARS[EARS.index("private func whenMicAnswers"):]
    answered = probe[probe.index("DispatchQueue.main.async {"):]
    stop = answered.index("if self.oldEngineOn {")
    assert stop < answered.index("then()")
    assert "self.engine.inputNode.removeTap(onBus: 0)" in answered[stop:stop + 200]
    assert "self.engine.stop()" in answered[stop:stop + 250]


def test_a_line_taken_only_by_her_own_follow_up_window_is_marked():
    """Her answer leaves her listening for a few seconds; the TV's next line, with no name in it, came in as theirs."""
    heard = EARS[EARS.index("var heard = Heard(text: text, at: now, addressed: true"):]
    heard = heard[:heard.index("handOver(")]
    assert "if followUp && !windowHis && !pressing && HerName.toHer(text, followUp: false) == nil { heard.followUp = true }" in heard
    # a window the person opened is theirs: Talk to her, their "stop"; one her answer opens is not
    listen = EARS[EARS.index("func listenNow()"):]
    assert "windowHis = true" in listen[:listen.index("onWake?()")]
    stop = EARS[EARS.index("the person said stop while she talked"):]
    assert "windowHis = true" in stop[:stop.index("newTask()")]
    # her answer's window is hers, except after "Yes?" to their name alone; a press's window is theirs
    spoke = EARS[EARS.index("if listen && !busy {"):]
    assert "windowHis = line.trimmingCharacters(in: .whitespaces) == Ears.wakeLine" in spoke[:300]
    opened = EARS[EARS.index("private func openWindow()"):]
    assert "windowHis = true" in opened[:opened.index("\n    }\n")]
    main = (Path(__file__).resolve().parents[1] / "app" / "Sources" / "Iris" / "main.swift").read_text(encoding="utf-8")
    assert 'if h.followUp == true { heard["follow_up"] = true }' in main
    api = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    assert '"follow_up": true' in api


def test_a_wait_for_the_microphone_asked_while_another_is_out_runs_when_it_answers():
    """One probe at a time: a press made, or hands-free switched on, while a restart's probe was still out was
    dropped, so the microphone never opened for it."""
    probe = EARS[EARS.index("private func whenMicAnswers"):]
    assert "guard !probing else { afterProbe = then; return }" in probe
    answered = probe[probe.index("DispatchQueue.main.async {"):]
    assert answered.index("then()") < answered.index("if let next = self.afterProbe { self.afterProbe = nil; next() }")
    assert "private var afterProbe: (() -> Void)?" in EARS


def test_a_press_the_microphone_never_answers_is_over_and_says_so():
    """CoreAudio can hang opening an input for minutes, and a press waited with it: the microphone opened whenever
    CoreAudio came back, long after the person had gone. A press still unanswered after micAnswerS ends and says so;
    a newer press is never ended by an older one's timer."""
    press = EARS[EARS.index("private func press()"):EARS.index("func start()")]
    assert press.index("pressN += 1") < press.index("endPressUnlessAnswered()") < press.index("whenMicAnswers")
    bound = EARS[EARS.index("private func endPressUnlessAnswered()"):]
    bound = bound[:bound.index("\n    }\n") + 6]
    assert "let mine = pressN" in bound and "Ears.micAnswerS" in bound
    assert "guard let self, self.pressing, self.pressN == mine, !self.running else { return }" in bound
    assert 'self.endPress(saying: "I can\'t hear you: the microphone isn\'t answering.' in bound
    assert "private var pressN = 0" in EARS


def test_a_line_taken_in_a_press_is_marked_pressed_and_forwarded():
    """A press is the one sure sign the line is the person's (a TV can say her name, never press the hotkey): what a
    press takes carries pressed, and /ears/next passes it on so an agent may answer it aloud."""
    assert "var pressed: Bool? = nil" in EARS
    taken = EARS[EARS.index("var heard = Heard(text: text"):]
    taken = taken[:taken.index("log(\"ears: heard")]
    # a press, or a window the person opened by hand (her menu's Talk), is theirs
    assert taken.index("if pressing || (followUp && windowPressed) { heard.pressed = true }") < taken.index("pressTook = true")
    root = Path(__file__).resolve().parents[1]
    main = (root / "app" / "Sources" / "Iris" / "main.swift").read_text(encoding="utf-8")
    assert 'if h.pressed == true { heard["pressed"] = true }' in main
    assert '"pressed": true' in (root / "docs" / "API.md").read_text(encoding="utf-8")


def test_over_a_talking_room_her_name_has_to_open_what_was_heard():
    """A TV line of 24 words with her name in the middle was taken as said to her and answered aloud. Over a talking
    room a line her name doesn't open (HerName.opens) is the room's: logged, never handed to an agent."""
    finish = EARS[EARS.index("if wasAddressed && !followUp && !HerName.opens(text) && roomBusyNow() {"):]
    block = finish[:finish.index("\n        }\n")]
    assert "not sent" in block and "return" in block
    assert "deliver(Heard(text: text, at: now, addressed: false), text: text)" in block
    assert EARS.index("!HerName.opens(text) && roomBusyNow()") < EARS.index("var heard = Heard(text: text, at: now, addressed: true")
