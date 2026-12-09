import Foundation

enum ScoutAppRoute: String, CaseIterable, Identifiable {
    case guardian
    case feed
    case library
    case spaces

    var id: String { rawValue }
    var title: String {
        switch self {
        case .guardian: return "Guardian"
        case .feed: return "Feed"
        case .library: return "Library"
        case .spaces: return "Spaces"
        }
    }
    var systemImage: String {
        switch self {
        case .guardian: return "bubble.left"
        case .feed: return "dot.radiowaves.left.and.right"
        case .library: return "cylinder"
        case .spaces: return "safari"
        }
    }
}

enum ScoutNavigationAction: Equatable {
    case route(ScoutAppRoute)
    case browseProjects
}

struct ScoutNavigationState {
    enum SidebarTab: Int {
        case threads
        case projects
    }

    var selectedRoute: ScoutAppRoute = .guardian
    private(set) var visitedRoutes: Set<ScoutAppRoute> = [.guardian]
    var sidebarTab: SidebarTab = .threads
    var isSidebarOpen = false

    var activeAction: ScoutNavigationAction {
        if isSidebarOpen && sidebarTab == .projects { return .browseProjects }
        return .route(selectedRoute)
    }

    mutating func activate(_ action: ScoutNavigationAction) {
        switch action {
        case .route(let route):
            visitedRoutes.insert(route)
            selectedRoute = route
            isSidebarOpen = false
        case .browseProjects:
            sidebarTab = .projects
            isSidebarOpen = true
        }
    }

    mutating func activate(_ shortcut: ScoutDockShortcut) {
        guard shortcut.isEligible else { return }
        activate(shortcut.action)
    }
}

/// Stable Dock identities intentionally differ from route identities: Projects
/// is an action that opens the existing browser, not a new root route.
enum ScoutDockShortcut: String, CaseIterable, Identifiable {
    case guardian
    case projects
    case library

    static let defaultOrder: [Self] = [.guardian, .projects, .library]

    var id: String { rawValue }
    var isEligible: Bool { true }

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

    func isSelected(in navigation: ScoutNavigationState) -> Bool {
        navigation.activeAction == action
    }
}
