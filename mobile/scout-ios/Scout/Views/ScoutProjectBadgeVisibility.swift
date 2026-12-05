import Foundation

enum ScoutProjectBadgeVisibility: Equatable {
    case hidden
    case scrolling
    case settling(until: ContinuousClock.Instant)
    case visible(until: ContinuousClock.Instant)

    static func orientation(threadID: Int?, now: ContinuousClock.Instant) -> Self {
        guard let threadID, threadID > 0 else { return .hidden }
        return .visible(until: now.advanced(by: .seconds(10)))
    }

    var showsBadge: Bool {
        if case .visible = self { return true }
        return false
    }

    var deadline: ContinuousClock.Instant? {
        switch self {
        case .settling(let deadline), .visible(let deadline): deadline
        case .hidden, .scrolling: nil
        }
    }

    mutating func scrollBegan() { self = .scrolling }

    mutating func scrollEnded(now: ContinuousClock.Instant) {
        guard self == .scrolling else { return }
        self = .settling(until: now.advanced(by: .milliseconds(800)))
    }

    mutating func indirectScrollMoved(now: ContinuousClock.Instant) {
        guard self != .scrolling else { return }
        self = .settling(until: now.advanced(by: .milliseconds(800)))
    }

    mutating func advance(from scheduled: Self, now: ContinuousClock.Instant) {
        guard self == scheduled, let deadline, now >= deadline else { return }
        switch self {
        case .settling: self = .visible(until: now.advanced(by: .seconds(10)))
        case .visible: self = .hidden
        case .hidden, .scrolling: break
        }
    }
}
