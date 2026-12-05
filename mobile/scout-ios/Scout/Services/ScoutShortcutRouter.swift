import Combine
import Foundation

/// A foreground handoff. Capture text stays in memory until the composer opens.
@MainActor
final class ScoutShortcutRouter: ObservableObject {
    static let shared = ScoutShortcutRouter()

    enum Destination {
        case thread(ScoutThreadReference)
        case task(ScoutThreadReference, taskID: String)
        case project(ScoutProjectReference)
        case library(ScoutLibraryReference)
        case draft(String, thread: ScoutThreadReference?, project: ScoutProjectReference?)
    }

    struct Request: Identifiable {
        let id = UUID()
        let scope: String
        let destination: Destination
    }

    @Published private(set) var pending: Request?
    private var queued: [Request] = []

    func enqueue(_ destination: Destination, scope: String) {
        let request = Request(scope: scope, destination: destination)
        if pending == nil {
            pending = request
        } else {
            queued.append(request)
        }
    }

    func take(_ id: UUID) -> Request? {
        guard let request = pending, request.id == id else { return nil }
        pending = queued.isEmpty ? nil : queued.removeFirst()
        return request
    }
}
