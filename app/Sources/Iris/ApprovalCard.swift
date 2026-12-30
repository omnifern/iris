import AppKit

/// An approval your agent asks for, answered on the Mac: what it wants to do, beside Iris, with Allow and
/// Deny. A click is only recorded here (`decisions`); your agent collects it from /iris/decisions and acts
/// on it once. The card never takes your typing (a non-activating panel); it goes when the ask runs out,
/// when your agent says it was answered elsewhere (/iris/ask_done), or when you click.
final class ApprovalCard: NSObject {
    static let shared = ApprovalCard()
    struct Decision { let id: String; let choice: String; let at: Date }
    private(set) var decisions: [Decision] = []
    private var panel: NSPanel?
    private(set) var showing = ""           // the approval on screen now (Core closes it when answered elsewhere)
    private var closeTimer: Timer?
    var frame: CGRect? { panel?.frame }       // where it is, for the day card to keep clear of (DayCard)
    private var showingText = ""
    private var buttons: [NSButton] = []
    private var waitTimer: Timer?
    /// after their click the card waits for Core to say what became of it (core/iris_approvals.tick: closed when
    /// done, offered again when it still waits, with her reason in her bubble). Core not answering in this long (her
    /// loop down, Friday's store unreadable): their buttons come back, so the card is never stuck.
    static let WAIT_S: TimeInterval = 20
    /// their click, as it's made (choice, what the card asked): Iris answers their Allow (Body.approvalAnswered).
    var onDecided: ((String, String) -> Void)?
    /// `Iris --approval-check` (main.swift): the card is kept and decided as on their screen, but no panel is
    /// made, so Core's contract is proved without anything shown to them.
    var headless = false

    /// the routes Core's core/iris_approvals uses, answered here for her app (App.route) and the check alike.
    nonisolated static let routes: Set<String> = ["/iris/ask", "/iris/ask_done", "/iris/decisions", "/iris/decisions_ack"]

    /// One of `routes`, answered on her main thread; `near` is her frame (the card goes beside it).
    func answer(_ path: String, _ body: [String: Any], near: CGRect) -> (Int, [String: Any]) {
        switch path {
        case "/iris/ask":
            // a Friday approval with Allow / Deny beside her (core/approvals._at_the_mac); the click
            // waits in /iris/decisions for Core, which decides it exactly once (core/approval_decide)
            let id = body["id"] as? String ?? ""
            let text = body["text"] as? String ?? ""
            guard !id.isEmpty, !text.isEmpty else { return (400, ["ok": false, "reason": "no_id_or_text"]) }
            let title = body["title"] as? String ?? "Approval needed"
            let until = (body["until"] as? Double).map { Date(timeIntervalSince1970: $0) }
            show(id: id, title: String(title.prefix(60)), text: String(text.prefix(420)), until: until, near: near)
            return (200, ["ok": true])
        case "/iris/ask_done":
            let id = body["id"] as? String ?? ""
            close(id: id.isEmpty ? nil : id)
            return (200, ["ok": true])
        case "/iris/decisions":
            return (200, ["ok": true, "decisions": pendingDecisions(), "showing": showing])
        case "/iris/decisions_ack":
            // Core confirms the clicks it decided; only those leave her list (review)
            let ids = (body["ids"] as? [Any] ?? []).compactMap { $0 as? String }
            ack(ids)
            return (200, ["ok": true])
        default:
            return (404, ["ok": false, "reason": "no_such_path"])
        }
    }

    /// Their clicks Core hasn't confirmed yet. Read, not taken (review emptied on read while Core waited 3 s
    /// for her busy main thread, a click was lost without a word); Core confirms each it decided (ack). One older
    /// than 10 minutes is dropped: an approval runs out by then.
    func pendingDecisions() -> [[String: String]] {
        decisions.removeAll { Date().timeIntervalSince($0.at) > 600 }
        return decisions.map { ["id": $0.id, "choice": $0.choice] }
    }

    func ack(_ ids: [String]) {
        decisions.removeAll { ids.contains($0.id) }
    }

    /// Shows the approval `id` next to `near` (her frame) until `until` (or 10 minutes, at most an hour).
    func show(id: String, title: String, text: String, until: Date?, near: CGRect) {
        close()
        showing = id
        showingText = text
        if headless {
            // the check's card: its buttons (what decide reads) and its timer, no panel
            buttons = [NSButton(title: "Deny", target: nil, action: nil), NSButton(title: "Allow", target: nil, action: nil)]
            let left = until.map { $0.timeIntervalSinceNow } ?? 600
            closeTimer = Timer.scheduledTimer(withTimeInterval: max(5, min(3600, left)), repeats: false) { [weak self] _ in
                MainActor.assumeIsolated { self?.close() }
            }
            log("approval card: shown \(id.prefix(8)) (headless)")
            return
        }
        let width: CGFloat = 320
        let body = NSTextField(wrappingLabelWithString: text)
        body.font = .preferredFont(forTextStyle: .body)
        body.textColor = .labelColor
        body.preferredMaxLayoutWidth = width - 28
        // accessibility pass: the title wraps too (a long one was cut off on one line)
        let head = NSTextField(wrappingLabelWithString: title)
        head.font = .systemFont(ofSize: NSFont.preferredFont(forTextStyle: .body).pointSize, weight: .semibold)
        head.textColor = .secondaryLabelColor
        head.preferredMaxLayoutWidth = width - 28
        let deny = NSButton(title: "Deny", target: self, action: #selector(denied(_:)))
        let allow = NSButton(title: "Allow", target: self, action: #selector(allowed(_:)))
        buttons = [deny, allow]
        for b in buttons { b.identifier = NSUserInterfaceItemIdentifier(id) }     // the approval its click answers
        // Allow is never a key the person might press while typing elsewhere: the card doesn't take focus when it shows,
        // and Allow has no key at all. Once the person clicks into the card, Tab moves between the buttons, Space presses
        // the focused one, and Esc denies (nothing runs).
        allow.keyEquivalent = ""
        deny.keyEquivalent = "\u{1b}"
        allow.bezelColor = .controlAccentColor
        for b in [deny, allow] { b.bezelStyle = .rounded; b.controlSize = .large }
        deny.setAccessibilityLabel("Deny: \(text)")
        allow.setAccessibilityLabel("Allow: \(text)")
        deny.nextKeyView = allow
        allow.nextKeyView = deny
        let buttons = NSStackView(views: [NSView(), deny, allow])
        buttons.orientation = .horizontal
        buttons.spacing = 8
        let stack = NSStackView(views: [head, body, buttons])
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 8
        stack.edgeInsets = NSEdgeInsets(top: 12, left: 14, bottom: 12, right: 14)
        stack.translatesAutoresizingMaskIntoConstraints = false
        buttons.translatesAutoresizingMaskIntoConstraints = false
        let fx = NSVisualEffectView()
        fx.material = .popover
        fx.state = .active
        fx.wantsLayer = true
        fx.layer?.cornerRadius = 12
        fx.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: fx.leadingAnchor), stack.trailingAnchor.constraint(equalTo: fx.trailingAnchor),
            stack.topAnchor.constraint(equalTo: fx.topAnchor), stack.bottomAnchor.constraint(equalTo: fx.bottomAnchor),
            buttons.widthAnchor.constraint(equalTo: stack.widthAnchor, constant: -28),
            fx.widthAnchor.constraint(equalToConstant: width),
        ])
        fx.layoutSubtreeIfNeeded()
        let size = NSSize(width: width, height: max(96, fx.fittingSize.height))
        let p = ApprovalPanel(contentRect: NSRect(origin: .zero, size: size),
                              styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        p.isOpaque = false
        p.backgroundColor = .clear
        p.hasShadow = true
        p.level = .floating
        p.hidesOnDeactivate = false
        p.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        p.contentView = fx
        fx.setAccessibilityElement(true)                     // VoiceOver hears the card as what it asks
        fx.setAccessibilityRole(.group)
        fx.setAccessibilityLabel("\(title): \(text)")
        p.setAccessibilityTitle(title)
        p.autorecalculatesKeyViewLoop = true
        p.setFrameOrigin(ApprovalCard.place(size: size, near: near))
        p.initialFirstResponder = deny
        p.orderFrontRegardless()                     // shown, never made key: their typing stays where it is
        panel = p
        NSAccessibility.post(element: fx, notification: .announcementRequested,
                             userInfo: [.announcement: "\(Config.agentName) asks for your approval: \(text)",
                                        .priority: NSAccessibilityPriorityLevel.high.rawValue])
        let left = until.map { $0.timeIntervalSinceNow } ?? 600
        // scheduled on the main run loop, so it fires on main
        closeTimer = Timer.scheduledTimer(withTimeInterval: max(5, min(3600, left)), repeats: false) { [weak self] _ in
            MainActor.assumeIsolated { self?.close() }
        }
        log("approval card: shown \(id.prefix(8))")
    }

    /// Closes the card for `id` (answered elsewhere), or whatever card is up when `id` is nil.
    func close(id: String? = nil) {
        if let id, id != showing { return }
        closeTimer?.invalidate(); closeTimer = nil
        waitTimer?.invalidate(); waitTimer = nil
        buttons = []
        panel?.orderOut(nil)
        panel = nil
        showing = ""
        showingText = ""
    }

    @objc private func allowed(_ b: NSButton) { decide("approve", on: b.identifier?.rawValue ?? "") }
    @objc private func denied(_ b: NSButton) { decide("reject", on: b.identifier?.rawValue ?? "") }

    /// `Iris --approval-check` presses a button as their click would ("approve" or "reject"), on the card up or
    /// on the one for `on`; nothing else calls it. True when it was taken as a click, as decide takes theirs.
    func press(_ choice: String, on id: String? = nil) -> Bool { decide(choice, on: id ?? showing) }
    /// The check's wait for an answer over, as waitTimer ends it: the buttons are back.
    func waitedOut() { waitTimer?.fire() }

    /// `id` is the approval on the card the person clicked, so a click never answers another one put up while the
    /// button was held down.
    @discardableResult
    private func decide(_ choice: String, on id: String) -> Bool {
        guard !showing.isEmpty, id == showing, buttons.allSatisfy({ $0.isEnabled }) else { return false }
        // The last word stands: Allow, no answer in WAIT_S, then Deny used to leave both, and the first was acted on
        decisions.removeAll { $0.id == showing }
        decisions.append(Decision(id: showing, choice: choice, at: Date()))
        log("approval card: \(choice) \(showing.prefix(8))")
        let what = showingText
        // the card stays, its buttons waiting, until Core decides (it closed here, before anything was decided,
        // so a decision that failed left no card to answer again)
        for b in buttons { b.isEnabled = false }
        waitTimer?.invalidate()
        waitTimer = Timer.scheduledTimer(withTimeInterval: ApprovalCard.WAIT_S, repeats: false) { [weak self] _ in
            MainActor.assumeIsolated {                       // scheduled on the main run loop
                guard let self, self.showing == id else { return }
                for b in self.buttons { b.isEnabled = true }
                log("approval card: no word from \(Config.agentName) on \(id.prefix(8)); its buttons are back")
            }
        }
        onDecided?(choice, what)
        return true
    }

    /// Beside her head, kept on the screen she's on.
    static func place(size: NSSize, near pet: CGRect) -> NSPoint {
        let screen = NSScreen.screens.first { $0.frame.intersects(pet) } ?? NSScreen.main
        let vf = screen?.visibleFrame ?? NSRect(x: 0, y: 0, width: 1440, height: 900)
        var o = NSPoint(x: pet.maxX + 8, y: pet.maxY - size.height)
        if o.x + size.width > vf.maxX { o.x = pet.minX - size.width - 8 }
        o.x = min(max(o.x, vf.minX + 8), vf.maxX - size.width - 8)
        o.y = min(max(o.y, vf.minY + 8), vf.maxY - size.height - 8)
        return o
    }
}

/// The approval card's panel: shown without taking focus (non-activating), but able to be the key window once the person
/// clicks into it, so its buttons take Tab, Space and Esc (accessibility pass). It never makes itself key.
final class ApprovalPanel: NSPanel {
    override var canBecomeKey: Bool { true }
}
