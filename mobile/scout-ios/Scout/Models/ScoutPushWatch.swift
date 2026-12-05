import Foundation

struct ScoutPushWatch: Codable, Identifiable {
    let id: UUID
    let generation: UUID
    let scope: String
    let sessionGeneration: Int
    let taskID: String
    let threadID: Int
    let expiresAt: Date

    static func retaining(_ watches: [Self], adding watch: Self, now: Date, sessionGeneration: Int) -> [Self] {
        watches.filter { $0.expiresAt > now && $0.sessionGeneration == sessionGeneration } + [watch]
    }

    static func route(_ id: UUID, in watches: [Self], scope: String? = nil, now: Date,
                      sessionGeneration: Int) -> Self? {
        watches.first {
            $0.id == id && $0.expiresAt > now && $0.sessionGeneration == sessionGeneration
                && (scope == nil || $0.scope == scope)
        }
    }
}
