import AVFoundation
import CoreAudio
import Foundation
import Speech

struct Fault: Error {
    let code: String
    let message: String
    init(_ code: String, _ message: String) { self.code = code; self.message = message }
}

final class Box<T>: @unchecked Sendable {
    private let lock = NSLock()
    private var value: T
    init(_ v: T) { value = v }
    func with<U>(_ f: (inout T) -> U) -> U { lock.lock(); defer { lock.unlock() }; return f(&value) }
    func get() -> T { with { $0 } }
}

func now() -> Double { ProcessInfo.processInfo.systemUptime }

func waitLoop(_ seconds: Double = 0.008) {
    if !RunLoop.current.run(mode: .default, before: Date(timeIntervalSinceNow: seconds)) {
        Thread.sleep(forTimeInterval: seconds)
    }
}

func emit(_ fields: [String: Any]) {
    guard var body = try? JSONSerialization.data(withJSONObject: fields, options: [.sortedKeys]) else { return }
    body.append(10)
    FileHandle.standardOutput.write(body)
}

func speechState() -> String {
    switch SFSpeechRecognizer.authorizationStatus() {
    case .authorized: return "authorized"
    case .notDetermined: return "not_determined"
    case .restricted: return "restricted"
    case .denied: return "denied"
    @unknown default: return "unknown"
    }
}

func micState() -> String {
    switch AVCaptureDevice.authorizationStatus(for: .audio) {
    case .authorized: return "authorized"
    case .notDetermined: return "not_determined"
    case .restricted: return "restricted"
    case .denied: return "denied"
    @unknown default: return "unknown"
    }
}

func localRecognizer() -> SFSpeechRecognizer? { SFSpeechRecognizer(locale: Locale(identifier: "en-US")) }

func scalar(_ id: AudioObjectID, _ selector: AudioObjectPropertySelector,
            _ scope: AudioObjectPropertyScope = kAudioObjectPropertyScopeGlobal) -> UInt32? {
    var address = AudioObjectPropertyAddress(mSelector: selector, mScope: scope, mElement: kAudioObjectPropertyElementMain)
    var value: UInt32 = 0
    var size = UInt32(MemoryLayout<UInt32>.size)
    let rc = AudioObjectGetPropertyData(id, &address, 0, nil, &size, &value)
    return rc == noErr && size == UInt32(MemoryLayout<UInt32>.size) ? value : nil
}
struct Route: Equatable {
    let id: UInt32
    let transport: UInt32
    let dataSource: UInt32?
    let privatePossible: Bool
}
func outputRoute() -> Route? {
    guard let id = scalar(AudioObjectID(kAudioObjectSystemObject), kAudioHardwarePropertyDefaultOutputDevice), id != 0,
          let transport = scalar(id, kAudioDevicePropertyTransportType) else { return nil }
    let source = scalar(id, kAudioDevicePropertyDataSource, kAudioDevicePropertyScopeOutput)
    // 'hdpn' is the CoreAudio headphone data source when exposed. Do not
    // assume a built-in speaker is private merely because the user set a flag.
    let privatePossible = (transport == kAudioDeviceTransportTypeBuiltIn && source == 0x6864706e)
        || transport == kAudioDeviceTransportTypeUSB
        || transport == kAudioDeviceTransportTypeBluetooth
        || transport == kAudioDeviceTransportTypeBluetoothLE
    return Route(id: id, transport: transport, dataSource: source, privatePossible: privatePossible)
}

let settingsHint = "Enable Speech Recognition and Microphone only if you want drawing session, then start it explicitly."
let modelHint = "Installed on-device US English recognition is unavailable. Use typed input; there is no network fallback."

func status() -> [String: Any] {
    let recognizer = localRecognizer()
    let local = recognizer?.supportsOnDeviceRecognition == true
    let usable = recognizer?.isAvailable == true
    let speech = speechState(), mic = micState()
    return ["event":"status","provider":"apple-speech-on-device","local":local,"available":usable,
            "speech_permission":speech,"microphone_permission":mic,
            "headphone_route_possible":outputRoute()?.privatePossible == true,
            "ready":local && usable && speech == "authorized" && mic == "authorized",
            "message":!local ? modelHint : (speech != "authorized" || mic != "authorized" ? settingsHint : (!usable ? "Local recognition is temporarily unavailable." : "Ready for explicit drawing session."))]
}

func authorize() throws {
    // Separate command for a user's explicit opt-in. No engine, input or model
    // request is opened, and permission does not start a drawing session.
    guard localRecognizer()?.supportsOnDeviceRecognition == true else { throw Fault("local_unavailable", modelHint) }
    let deadline = now() + 65
    if speechState() == "not_determined" {
        let done = Box(false)
        SFSpeechRecognizer.requestAuthorization { _ in done.with { $0 = true } }
        while !done.get() && now() < deadline { waitLoop() }
    }
    if speechState() == "authorized" && micState() == "not_determined" {
        let done = Box(false)
        AVCaptureDevice.requestAccess(for: .audio) { _ in done.with { $0 = true } }
        while !done.get() && now() < deadline { waitLoop() }
    }
    emit(status())
}

struct AudioBlock {
    let pcm: AVAudioPCMBuffer
    let seconds: Double
    let rms: Double
    static func copy(_ original: AVAudioPCMBuffer) -> AudioBlock? {
        let fs = original.format.sampleRate
        let frames = Int(original.frameLength)
        let channels = Int(original.format.channelCount)
        guard fs >= 8000 && fs <= 192000, channels > 0 && channels <= 8,
              frames > 0 && frames <= 8192 && Double(frames)/fs <= 0.3,
              let src = original.floatChannelData,
              let allocated = AVAudioPCMBuffer(pcmFormat: original.format, frameCapacity: original.frameLength),
              let dst = allocated.floatChannelData else { return nil }
        var energy: Double = 0
        for c in 0..<channels {
            dst[c].update(from: src[c], count: frames)
            for i in stride(from: 0, to: frames, by: 4) {
                let sample = Double(src[c][i])
                if sample.isFinite { energy += sample * sample }
            }
        }
        allocated.frameLength = original.frameLength
        let denominator = channels * ((frames + 3) / 4)
        return AudioBlock(pcm:allocated, seconds:Double(frames)/fs, rms:sqrt(energy/Double(denominator)))
    }
}

// The tap only clones bounded buffers and publishes to a short non-disk mailbox.
// No recognition, control handling, filesystem or logging from the tap thread.
struct Inbox {
    var blocks: [AudioBlock] = []
    var overrun = false
}
enum RecognitionFailure {
    case noSpeech, unavailable

    init(_ error: NSError) {
        // SFSpeechRecognitionTask.h documents 1110 ("Failed to recognize any
        // speech"). Do not use localized descriptions or recover connection,
        // authorization, device, or unrecognized framework errors as silence.
        self = error.domain == "kAFAssistantErrorDomain" && error.code == 1110 ? .noSpeech : .unavailable
    }
}

struct Recognition {
    var partial = ""
    var revision = 0
    var final: String?
    var failure: RecognitionFailure?
    var failed: Bool { failure != nil }
}
final class Utterance {
    let id: Int
    let request: SFSpeechAudioBufferRecognitionRequest
    let task: SFSpeechRecognitionTask
    let box: Box<Recognition>
    var sent = 0
    var lastPartial: Double = 0
    var endedAt: Double?

    init(_ id: Int, _ recognizer: SFSpeechRecognizer) throws {
        guard recognizer.supportsOnDeviceRecognition && recognizer.isAvailable else { throw Fault("local_unavailable", modelHint) }
        self.id = id
        let req = SFSpeechAudioBufferRecognitionRequest()
        req.requiresOnDeviceRecognition = true
        req.shouldReportPartialResults = true
        req.taskHint = .dictation
        req.contextualStrings = ["box","circle","arrow","double headed arrow","label","RAM","GPU","CPU","database","above","below","left","right"]
        request = req
        let status = Box(Recognition())
        box = status
        task = recognizer.recognitionTask(with: req) { result, error in
            status.with { value in
                guard value.final == nil && !value.failed else { return }
                if let result {
                    let s = result.bestTranscription.formattedString.trimmingCharacters(in: .whitespacesAndNewlines)
                    if result.isFinal {
                        value.final = s.utf8.count <= 8192 ? s : ""
                    } else if s != value.partial && !s.isEmpty && s.utf8.count <= 8192 {
                        value.partial = s; value.revision += 1
                    }
                } else if let error { value.failure = RecognitionFailure(error as NSError) }
            }
        }
    }

    func end() {
        if endedAt == nil { endedAt = now(); request.endAudio() }
    }
    func cancel() { end(); task.cancel() }
}

// PTT deliberately bypasses silence-based segmentation: a short pause inside
// one hold must never turn a single correction into two board edits.
func heldTurn(_ recognizer: SFSpeechRecognizer, _ engine: AVAudioEngine,
              _ inbox: Box<Inbox>, _ command: Box<String>, _ closeCapture: () -> Void,
              _ checkRoute: () throws -> Void, _ publish: (String, [String:Any]) -> Void) throws {
    let started = now()
    var lastAudio = started, nextCheck = started, sentReady = false
    var voiced = 0.0, sentPartial = 0, lastPartial = 0.0
    var job: Utterance?
    defer { job?.cancel() }

    func drain() throws {
        let received = inbox.with { x in let old = x; x = Inbox(); return old }
        if received.overrun { throw Fault("input_overrun", "Input buffer overrun; repeat the command.") }
        for block in received.blocks {
            if job == nil { job = try Utterance(1, recognizer) }
            if block.rms >= 0.013 { voiced += block.seconds }
            if let job {
                if job.box.get().final == nil { job.request.append(block.pcm) }
                else if block.rms >= 0.016 {
                    throw Fault("early_endpoint", "Recognition ended before you finished. Nothing submitted.")
                }
            }
            lastAudio = now()
        }
    }

    while command.get() == "start" {
        if now() - started > 18 { throw Fault("turn_too_long", "Hold exceeded 18 seconds; nothing submitted.") }
        if now() >= nextCheck {
            try checkRoute()
            guard engine.isRunning, speechState() == "authorized", micState() == "authorized" else {
                throw Fault("capture_lost", "Input or its permission changed; nothing submitted.")
            }
            nextCheck = now() + 0.075
        }
        try drain()
        if let job {
            if !sentReady { publish("ready", [:]); sentReady = true }
            let result = job.box.get()
            if result.failed { throw Fault("recognition_failed", "Local recognition failed; release and retry.") }
            if result.revision > sentPartial && now() - lastPartial >= 0.075 {
                publish("partial", ["turn":1, "text":result.partial])
                sentPartial = result.revision
                lastPartial = now()
            }
        }
        if now() - lastAudio > 3 { throw Fault("input_timeout", "No microphone samples arrived. Check Sound > Input.") }
        waitLoop()
    }
    guard command.get() == "finish" else { return } // Escape/EOF: discard.
    closeCapture()
    publish("capture_stopped", [:]) // actual engine and tap have both been stopped.
    try checkRoute()
    try drain() // consume bounded samples queued BEFORE key-up only
    guard let job, voiced >= 0.07 else {
        publish("ptt_done", [:]); return // quiet press is not a drawing instruction
    }
    job.end()
    let deadline = now() + 3.2
    while command.get() == "finish" && now() < deadline {
        let result = job.box.get()
        if let final = result.final, !final.isEmpty {
            try checkRoute()
            guard speechState() == "authorized", micState() == "authorized" else {
                throw Fault("permission_changed", "Local voice permission changed. Nothing submitted.")
            }
            publish("utterance", ["turn":1, "text":final])
            publish("ptt_done", [:])
            return
        }
        if result.failed || result.final != nil { break }
        waitLoop()
    }
    if command.get() != "end" {
        throw Fault("no_final", "No final local transcript; microphone is off. Try again or type.")
    }
}

func session(_ stream: Int, _ mode: String) throws {
    let ptt = mode == "ptt", headphones = mode == "headphones"
    guard let recognizer = localRecognizer(), recognizer.supportsOnDeviceRecognition else { throw Fault("local_unavailable", modelHint) }
    guard speechState() == "authorized" && micState() == "authorized" else { throw Fault("permission_required", settingsHint) }
    guard recognizer.isAvailable else { throw Fault("local_unavailable", modelHint) }
    let route = outputRoute()
    if headphones && route?.privatePossible != true {
        throw Fault("headphone_route_required", "Choose a private headphone output in Sound settings before starting this mode.")
    }

    let command = Box("")
    DispatchQueue.global(qos: .userInteractive).async {
        while let line = readLine() {
            if line == "start" { command.with { if $0.isEmpty { $0 = "start" } } }
            else if line == "finish" && ptt { command.with { if $0 == "start" { $0 = "finish" } } }
            else if line == "end" { command.with { $0 = "end" }; return }
        }
        command.with { $0 = "end" }
    }
    var sequence = 0
    func publish(_ event: String, _ fields: [String:Any] = [:]) {
        guard command.get() != "end" else { return }
        sequence += 1
        var result = fields
        result["event"] = event
        result["stream"] = stream
        result["sequence"] = sequence
        emit(result)
    }
    publish("armed")
    let armDeadline = now() + 4
    while command.get().isEmpty && now() < armDeadline { waitLoop() }
    func beginAllowed() -> Bool {
        if command.get() == "start" { return true }
        if ptt && command.get() == "finish" { publish("capture_stopped"); publish("ptt_done") }
        return false
    }
    guard beginAllowed() else { return }
    if outputRoute() != route { throw Fault("output_changed", "Output changed; start a fresh session after checking your headphones.") }
    let engine = AVAudioEngine()
    let node = engine.inputNode
    let format = node.outputFormat(forBus: 0)
    guard format.commonFormat == .pcmFormatFloat32, !format.isInterleaved,
          (8000...192000).contains(format.sampleRate), (1...8).contains(format.channelCount) else {
        throw Fault("input_unavailable", "The input device cannot provide the local recognition format; check Sound > Input or type.")
    }
    let inputDevice = scalar(AudioObjectID(kAudioObjectSystemObject), kAudioHardwarePropertyDefaultInputDevice)
    guard let inputDevice, inputDevice != 0 else {
        throw Fault("input_unavailable", "No local input device is available; type or start again.")
    }
    let inbox = Box(Inbox())
    node.installTap(onBus: 0, bufferSize: 1024, format: format) { buffer, _ in
        guard command.get() == "start" else { return }
        if let copy = AudioBlock.copy(buffer) {
            inbox.with { x in
                if x.blocks.count >= 20 { x.blocks.removeAll(); x.overrun = true }
                else { x.blocks.append(copy) }
            }
        }
    }
    var active: Utterance?
    var tapInstalled = true
    func closeCapture() {
        if tapInstalled { engine.stop(); node.removeTap(onBus: 0); tapInstalled = false }
    }
    defer { closeCapture(); active?.cancel() }
    engine.prepare()
    guard beginAllowed() else { return }
    do { try engine.start() }
    catch { throw Fault("input_unavailable", "The local microphone could not start. Check the input device and permissions.") }

    func checkRoute() throws {
        if outputRoute() != route {
            throw Fault("output_changed", "Output device changed. Microphone closed; check the route and start again.")
        }
        if scalar(AudioObjectID(kAudioObjectSystemObject), kAudioHardwarePropertyDefaultInputDevice) != inputDevice {
            throw Fault("input_changed", "Input device changed. Microphone closed; check the route and start again.")
        }
    }
    if ptt {
        try heldTurn(recognizer, engine, inbox, command, closeCapture, checkRoute, publish)
        return
    }

    let deadline = now() + 1200   // finite opt-in session, no background hotword mode
    let firstBuffer = now() + 3
    var nextProbe = now()
    var nextPermissionCheck = now()
    var lastBuffer = now()
    var ready = false
    var turn = 0
    var previous: [AudioBlock] = []
    var finalization = FinalizationBuffer<AudioBlock>()
    var retained: [AudioBlock] = []
    var detector = Detector()
    var consecutiveFinalTimeouts = 0
    var blockedUntilQuiet = false
    var quietAfterLimit = 0.0
    while command.get() == "start" {
        let currentTime = now()
        if currentTime >= deadline { throw Fault("session_expired", "Voice session ended after 20 minutes. Start again when ready.") }
        if currentTime >= nextPermissionCheck {
            guard speechState() == "authorized" && micState() == "authorized" else {
                throw Fault("permission_changed", "Local voice permission changed. Microphone closed.")
            }
            nextPermissionCheck = currentTime + 1
        }
        if currentTime >= nextProbe {
            try checkRoute()
            if !engine.isRunning { throw Fault("input_lost", "The input device stopped. Start again or type.") }
            nextProbe = currentTime + 0.075
        }
        let received = inbox.with { x in let old = x; x = Inbox(); return old }
        if received.overrun { throw Fault("input_overrun", "The Mac could not keep up with local voice. The microphone was closed.") }
        if !received.blocks.isEmpty {
            lastBuffer = currentTime
            if !ready { publish("ready"); ready = true }
        } else if (!ready && currentTime >= firstBuffer) || (ready && currentTime - lastBuffer >= 3) {
            throw Fault("input_timeout", "No microphone samples arrived. Check Sound > Input or type.")
        }
        let blocks = retained + received.blocks
        retained.removeAll()
        for block in blocks {
            guard command.get() == "start" else { break }
            if blockedUntilQuiet {
                quietAfterLimit = block.rms < 0.007 ? quietAfterLimit + block.seconds : 0
                if quietAfterLimit >= 0.62 { blockedUntilQuiet = false; detector.reset() }
                continue
            }
            if let job = active {
                if job.endedAt != nil {
                    let size = Int(block.pcm.frameLength) * Int(block.pcm.format.channelCount) * MemoryLayout<Float>.stride
                    guard finalization.append(block, size: size, duration: block.seconds) else {
                        throw Fault("pending_overrun", "Speech arrived faster than recognition. Listening stopped; check the board and repeat unshown commands.")
                    }
                    continue
                }
                if job.box.get().final != nil {
                    // The provider can occasionally endpoint before our silence
                    // gate. Do not silently discard speech after such a final.
                    if block.rms >= 0.016 {
                        job.cancel(); active = nil; detector.reset()
                        publish("turn_error", ["turn":job.id,"code":"early_endpoint",
                                "message":"Recognition ended before you finished. Repeat that turn or type."])
                        blockedUntilQuiet = true; quietAfterLimit = 0
                        continue
                    }
                } else {
                    job.request.append(block.pcm)
                }
                switch detector.push(rms: block.rms, seconds: block.seconds) {
                case .silence:
                    job.end()
                case .noise:
                    job.cancel(); active = nil
                    publish("idle", ["turn":job.id])
                    previous.removeAll()
                case .limit:
                    job.cancel(); active = nil
                    publish("turn_error", ["turn":job.id,"code":"turn_too_long",
                            "message":"This turn exceeded 18 seconds and was not submitted. Try a shorter question."])
                    previous.removeAll()
                    blockedUntilQuiet = true; quietAfterLimit = 0
                default: break
                }
            } else {
                previous.append(block)
                while previous.reduce(0.0, { $0 + $1.seconds }) > 0.25 { previous.removeFirst() }
                if detector.push(rms: block.rms, seconds: block.seconds) == .onset {
                    turn += 1
                    active = try Utterance(turn, recognizer)
                    for old in previous { active?.request.append(old.pcm) }
                    previous.removeAll()
                    publish("speech_start", ["turn":turn])
                }
            }
        }
        if let job = active {
            let result = job.box.get()
            if result.failure == .unavailable {
                throw Fault("recognition_failed", "Local recognition became unavailable. Microphone closed; check voice access or type.")
            }
            if let ended = job.endedAt {
                if let final = result.final, !final.isEmpty {
                    try checkRoute()
                    publish("utterance", ["turn":job.id,"text":final])
                    job.cancel(); active = nil; detector.reset()
                    consecutiveFinalTimeouts = 0
                    retained = finalization.drain()
                } else if result.failed || result.final != nil || now() - ended > 3.2 {
                    let timedOut = !result.failed && result.final == nil
                    consecutiveFinalTimeouts = timedOut ? consecutiveFinalTimeouts + 1 : 0
                    if consecutiveFinalTimeouts >= 3 {
                        throw Fault("recognition_failed", "Local recognition repeatedly timed out. Microphone closed; restart or type.")
                    }
                    publish("turn_error", ["turn":job.id,"code":result.failure == .noSpeech ? "no_speech" : "no_final",
                            "message":"This turn had no final local transcript; speak again or type."])
                    job.cancel(); active = nil; detector.reset()
                    retained = finalization.drain()
                }
            } else if result.failed {
                consecutiveFinalTimeouts = 0
                publish("turn_error", ["turn":job.id,"code":"no_speech","message":"No speech recognized in that turn."])
                job.cancel(); active = nil; detector.reset()
                // Do not reinterpret the tail of this discarded turn as a new command.
                blockedUntilQuiet = true; quietAfterLimit = 0
            } else if result.revision > job.sent, currentTime - job.lastPartial >= 0.075 {
                publish("partial", ["turn":job.id,"text":result.partial])
                job.sent = result.revision; job.lastPartial = currentTime
            }
        }
        waitLoop()
    }
}

// These commands cannot capture: only session enters the engine, after gates.
let args = Array(CommandLine.arguments.dropFirst())
let stream = args.first == "session" && args.count == 3 ? Int(args[1]) : nil
do {
    switch args.first {
    case "vad-self-test" where args.count == 1:
        var result = vadSelfTest()
        let samples: [(String, Int, RecognitionFailure)] = [
            ("kAFAssistantErrorDomain", 1110, .noSpeech),
            ("kAFAssistantErrorDomain", 1107, .unavailable),
            ("kAFAssistantErrorDomain", 1700, .unavailable),
            ("kLSRErrorDomain", 1110, .unavailable)
        ]
        let classification = samples.allSatisfy { RecognitionFailure(NSError(domain: $0.0, code: $0.1)) == $0.2 }
        result["no_speech_classifier"] = classification
        result["passed"] = result["passed"] as? Bool == true && classification
        emit(result)
        if result["passed"] as? Bool != true { exit(4) }
    case "status" where args.count == 1: emit(status())
    case "authorize" where args.count == 1: try authorize()
    case "session":
        guard let stream, stream >= 0, stream <= 9_007_199_254_740_991, ["headphones","speakers","ptt"].contains(args[2]) else {
            throw Fault("usage", "Expected session STREAM headphones|speakers|ptt.")
        }
        try session(stream, args[2])
    default: throw Fault("usage", "Expected status, authorize, vad-self-test or session.")
    }
} catch {
    let fault = error as? Fault ?? Fault("native_voice_failed", "Local voice closed unexpectedly.")
    var fields: [String:Any] = ["event":"error","code":fault.code,"message":fault.message]
    if let stream { fields["stream"] = stream }
    emit(fields)
    exit(2)
}
