import Foundation
import XCTest
@testable import Scout

final class ScoutDockNavigationTests: XCTestCase {
    func testDefaultShortcutsReuseExistingDestinationsAndGlyphs() {
        let order = ScoutDockShortcut.defaultOrder
        XCTAssertEqual(order.map(\.id), ["guardian", "projects", "library"])
        XCTAssertEqual(Set(ScoutDockShortcut.allCases), Set(order))
        XCTAssertEqual(order.map(\.action), [.route(.guardian), .browseProjects, .route(.library)])
        XCTAssertEqual(order.map(\.systemImage), [ScoutAppRoute.guardian.systemImage, "folder", ScoutAppRoute.library.systemImage])
    }

    func testProjectsOpensSidebarOverCurrentRouteAndKeepsVisitedLayers() {
        var navigation = ScoutNavigationState()
        navigation.activate(ScoutDockShortcut.library.action)
        let visited = navigation.visitedRoutes

        navigation.activate(ScoutDockShortcut.projects.action)
        XCTAssertTrue(navigation.isSidebarOpen)
        XCTAssertEqual(navigation.sidebarTab, .projects)
        XCTAssertEqual(navigation.activeAction, .browseProjects)
        XCTAssertEqual(navigation.selectedRoute, .library)
        XCTAssertEqual(navigation.visitedRoutes, visited)

        navigation.isSidebarOpen = false
        XCTAssertEqual(navigation.activeAction, .route(.library))
    }

    func testAllExistingRouteActionsCloseSidebarAndSelectTheirLayers() {
        var navigation = ScoutNavigationState()
        for route in ScoutAppRoute.allCases {
            navigation.activate(.browseProjects)
            navigation.activate(.route(route))
            XCTAssertFalse(navigation.isSidebarOpen)
            XCTAssertEqual(navigation.activeAction, .route(route))
        }
        XCTAssertEqual(navigation.visitedRoutes, Set(ScoutAppRoute.allCases))
    }
}

final class ScoutDockPreferenceTests: XCTestCase {
    private let suiteName = "ScoutDockPreferenceTests." + UUID().uuidString
    private var defaults: UserDefaults!
    private var selection: ScoutDockPreferences.Selection?

    private var preferences: ScoutDockPreferences {
        ScoutDockPreferences(defaults: defaults) { self.selection }
    }

    private let primaryKey = "scout.dock.order.v1.primary"

    override func setUpWithError() throws {
        defaults = try XCTUnwrap(UserDefaults(suiteName: suiteName))
        selection = .init(scope: "primary", accountGeneration: 1)
    }

    override func tearDown() {
        defaults?.removePersistentDomain(forName: suiteName)
        super.tearDown()
    }

    func testMissingUnreadableAndWhollyIneligibleDataUseDefaults() {
        XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)
        defaults.set("not stored as data", forKey: primaryKey)
        XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)
        for payload in ["garbage", "[null]", #"["feed","spaces","documents"]"#] {
            defaults.set(Data(payload.utf8), forKey: primaryKey)
            XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)
        }
    }

    func testValidShortcutsKeepFirstOccurrenceAndRelativeOrder() {
        let payload = #"["library","feed","library","projects","documents","spaces","guardian"]"#
        defaults.set(Data(payload.utf8), forKey: primaryKey)
        XCTAssertEqual(preferences.load().order, [.library, .projects, .guardian])
    }

    func testSavePersistsOrderAndIntentionalRemoval() throws {
        XCTAssertTrue(preferences.save([.library, .projects, .library], from: preferences.load()))
        let savedData = try XCTUnwrap(defaults.data(forKey: primaryKey))
        XCTAssertEqual(try JSONDecoder().decode([String].self, from: savedData), ["library", "projects"])
        XCTAssertEqual(preferences.load().order, [.library, .projects])

        XCTAssertTrue(preferences.save([], from: preferences.load()))
        XCTAssertEqual(preferences.load().order, [])
    }

    func testScopeAndAccountGenerationChangesRejectStaleEdits() {
        let original = preferences.load()
        XCTAssertTrue(preferences.save([.guardian], from: original))

        selection = .init(scope: "secondary", accountGeneration: 1)
        XCTAssertFalse(preferences.save([], from: original))
        XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)
        XCTAssertTrue(preferences.save([.library], from: preferences.load()))

        selection = .init(scope: "primary", accountGeneration: 2)
        XCTAssertFalse(preferences.save([], from: original))
        XCTAssertEqual(preferences.load().order, [.guardian])
        selection = .init(scope: "secondary", accountGeneration: 2)
        XCTAssertEqual(preferences.load().order, [.library])
    }

    func testMissingScopeUsesDefaultsAndCannotWrite() {
        let authenticated = preferences.load()
        XCTAssertTrue(preferences.save([.library], from: authenticated))

        selection = nil
        let signedOut = preferences.load()
        XCTAssertEqual(signedOut.order, ScoutDockShortcut.defaultOrder)
        XCTAssertFalse(preferences.save([], from: signedOut))
        XCTAssertFalse(preferences.save([], from: authenticated))
        selection = authenticated.selection
        XCTAssertEqual(preferences.load().order, [.library])
    }
}
