import ActivityKit
import Foundation

struct ScoutTaskActivity: ActivityAttributes {
    struct ContentState: Codable, Hashable {
        enum Phase: String, Codable {
            case waiting, working, ready, failed, cancelled

            var title: String {
                switch self {
                case .waiting: return "Waiting for Guardian"
                case .working: return "Guardian is working"
                case .ready: return "Reply ready"
                case .failed: return "Guardian couldn't finish"
                case .cancelled: return "Reply cancelled"
                }
            }

            var symbol: String {
                switch self {
                case .waiting, .working: return "sparkles"
                case .ready: return "checkmark.circle"
                case .failed: return "exclamationmark.circle"
                case .cancelled: return "xmark.circle"
                }
            }
        }

        let phase: Phase
    }

    let watchID: UUID

    var url: URL? { URL(string: "codexify-scout://task-watch/\(watchID.uuidString)") }
}
