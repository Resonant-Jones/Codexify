import XCTest
@testable import Scout

final class ScoutDockNavigationTests: XCTestCase {
    func testRegistryUsesExistingActionsAndOnlyAdmitsDefaultShortcuts() {
        XCTAssertEqual(ScoutDockShortcut.defaultOrder, [.guardian, .projects, .library])
        XCTAssertEqual(ScoutDockShortcut.allCases, ScoutDockShortcut.defaultOrder)
        XCTAssertEqual(ScoutDockShortcut.allCases.map(\.id), ["guardian", "projects", "library"])
        XCTAssertEqual(ScoutDockShortcut.guardian.title, ScoutAppRoute.guardian.title)
        XCTAssertEqual(ScoutDockShortcut.guardian.systemImage, ScoutAppRoute.guardian.systemImage)
        XCTAssertEqual(ScoutDockShortcut.projects.action, .browseProjects)
        XCTAssertEqual(ScoutDockShortcut.projects.title, "Projects")
        XCTAssertEqual(ScoutDockShortcut.projects.systemImage, "folder")
        XCTAssertEqual(ScoutDockShortcut.library.action, .route(.library))
        XCTAssertFalse(ScoutDockShortcut.allCases.contains { $0.action == .route(.feed) || $0.action == .route(.spaces) })
    }

    func testProjectBrowserOverlayPreservesCurrentRouteAndCloseRestoresSelection() {
        var navigation = ScoutNavigationState()
        navigation.activate(.route(.library))
        let visited = navigation.visitedRoutes

        navigation.activate(ScoutDockShortcut.projects)
        XCTAssertTrue(navigation.isSidebarOpen)
        XCTAssertEqual(navigation.sidebarTab, .projects)
        XCTAssertEqual(navigation.selectedRoute, .library)
        XCTAssertEqual(navigation.activeAction, .browseProjects)
        XCTAssertEqual(navigation.visitedRoutes, visited)
        XCTAssertTrue(ScoutDockShortcut.projects.isSelected(in: navigation))

        navigation.isSidebarOpen = false
        XCTAssertEqual(navigation.activeAction, .route(.library))
        XCTAssertFalse(ScoutDockShortcut.projects.isSelected(in: navigation))
    }

    func testGuardianRestoresRouteWithoutChangingNavigationStackOwnership() {
        var navigation = ScoutNavigationState()
        navigation.activate(.route(.library))
        navigation.activate(ScoutDockShortcut.projects)
        navigation.activate(ScoutDockShortcut.guardian)

        XCTAssertEqual(navigation.selectedRoute, .guardian)
        XCTAssertFalse(navigation.isSidebarOpen)
        XCTAssertEqual(navigation.activeAction, .route(.guardian))
        XCTAssertTrue(ScoutDockShortcut.guardian.isSelected(in: navigation))
    }

    func testEveryExistingRouteCanStillBeActivated() {
        var navigation = ScoutNavigationState()
        for route in ScoutAppRoute.allCases {
            navigation.activate(.browseProjects)
            navigation.activate(.route(route))
            XCTAssertFalse(navigation.isSidebarOpen)
            XCTAssertEqual(navigation.selectedRoute, route)
            XCTAssertTrue(navigation.visitedRoutes.contains(route))
        }
    }
}
