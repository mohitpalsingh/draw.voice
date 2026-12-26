import Foundation

// Frame-clocked bounded energy endpointing. No wall time, model, files or device
// needed to test these decisions. This is not a semantic/learned VAD.
struct Detector {
    enum Edge: String { case onset, silence, noise, limit }
    private(set) var inTurn = false
    private var floor: Double = 0.003
    private var consecutive: Double = 0
    private var voiced: Double = 0
    private var quiet: Double = 0
    private var length: Double = 0

    mutating func reset() {
        inTurn = false; consecutive = 0; voiced = 0; quiet = 0; length = 0
    }

    mutating func push(rms: Double, seconds: Double) -> Edge? {
        guard rms.isFinite, rms >= 0, seconds.isFinite, 0 < seconds, seconds <= 0.3 else { return nil }
        let threshold = inTurn ? max(0.007, floor * 2.3) : max(0.013, floor * 3.2)
        let speech = rms >= threshold
        if !inTurn {
            if !speech { floor += (min(rms, 0.018) - floor) * min(0.23, seconds * 0.8) }
            consecutive = speech ? consecutive + seconds : 0
            if consecutive >= 0.070 {
                inTurn = true
                voiced = consecutive; length = consecutive; quiet = 0
                return .onset
            }
        } else {
            length += seconds
            if speech { voiced += seconds; quiet = 0 } else { quiet += seconds }
            if quiet >= 0.62 {
                let edge: Edge = voiced >= 0.16 ? .silence : .noise
                reset(); return edge
            }
            if length >= 18 { reset(); return .limit }
        }
        return nil
    }
}

// Preserve complete input arriving while Apple finalizes the preceding turn.
// This is a short in-memory handoff, never a recording. Fail visibly on overflow.
struct FinalizationBuffer<Block> {
    private var blocks: [Block] = []
    private var bytes = 0
    private var seconds = 0.0
    mutating func append(_ block: Block, size: Int, duration: Double) -> Bool {
        guard size > 0, duration > 0, blocks.count < 700,
              bytes + size <= 8 * 1024 * 1024, seconds + duration <= 3.6 else { return false }
        blocks.append(block); bytes += size; seconds += duration
        return true
    }
    mutating func drain() -> [Block] {
        let result = blocks
        blocks.removeAll(); bytes = 0; seconds = 0
        return result
    }
}

func vadSelfTest() -> [String: Any] {
    var d = Detector()
    var edges: [String] = []
    func inject(_ audioRMS: Double, _ blocks: Int) {
        for _ in 0..<blocks { if let edge = d.push(rms: audioRMS, seconds: 0.02) { edges.append(edge.rawValue) } }
    }
    inject(0.001, 100)        // a long quiet lead, no transcription
    inject(0.030, 10)
    inject(0.001, 15)         // short pause keeps the thought open
    inject(0.021, 19)
    inject(0.001, 34)
    inject(0.025, 5)          // impulse/noise, abort instead of route
    inject(0.001, 34)
    inject(0.028, 12)
    inject(0.001, 34)
    inject(0.065, 920)        // runaway voiced input is bounded
    let expected = ["onset","silence","onset","noise","onset","silence","onset","limit","onset"]
    var handoff = FinalizationBuffer<Int>()
    let shortGap = (0..<70).allSatisfy { handoff.append($0, size: 1920, duration: 0.02) }
    let intact = handoff.drain() == Array(0..<70) && handoff.drain().isEmpty
    let bounded = !handoff.append(0, size: 9*1024*1024, duration: 0.02)
    return ["finalization_handoff":shortGap && intact && bounded, "event":"vad_self_test","passed":edges == expected && shortGap && intact && bounded,"edges":edges,"physical_mic":false]
}
