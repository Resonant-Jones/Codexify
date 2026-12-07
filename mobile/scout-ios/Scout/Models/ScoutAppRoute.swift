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
    enum SidebarTab {
        case threads, projects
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
}
