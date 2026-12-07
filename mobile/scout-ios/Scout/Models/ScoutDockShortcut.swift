import Foundation

enum ScoutDockShortcut: String, CaseIterable, Identifiable {
    case guardian, projects, library

    static let defaultOrder: [Self] = [.guardian, .projects, .library]

    var id: String { rawValue }

    var action: ScoutNavigationAction {
        switch self {
        case .guardian: return .route(.guardian)
        case .projects: return .browseProjects
        case .library: return .route(.library)
        }
    }

    var title: String {
        switch action {
        case .route(let route): return route.title
        case .browseProjects: return "Projects"
        }
    }

    var systemImage: String {
        switch action {
        case .route(let route): return route.systemImage
        case .browseProjects: return "folder"
        }
    }
}
