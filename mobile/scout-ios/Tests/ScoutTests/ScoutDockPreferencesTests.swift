import Foundation
import XCTest
@testable import Scout

final class ScoutDockPreferencesTests: XCTestCase {
    private let suiteName = "ScoutDockPreferencesTests." + UUID().uuidString
    private var defaults: UserDefaults!
    private var selection: ScoutDockPreferences.Selection?

    private var preferences: ScoutDockPreferences {
        ScoutDockPreferences(defaults: defaults) {
            guard let captured = self.selection else { return nil }
            return (captured, { self.selection == captured })
        }
    }

    func testEditorStagesReordersResetsAndCommitsEmpty() {
        var edit = ScoutDockEditSession(snapshot: preferences.load())
        edit.move(.library, by: -2)
        edit.remove(.guardian)
        XCTAssertEqual(edit.order, [.library, .projects])
        XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)
        edit.insert(.guardian, at: 1)
        XCTAssertEqual(edit.order, [.library, .guardian, .projects])
        XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)
        edit.reset()
        XCTAssertEqual(edit.order, ScoutDockShortcut.defaultOrder)
        for item in ScoutDockShortcut.defaultOrder { edit.remove(item) }
        XCTAssertTrue(edit.commit(using: preferences))
        XCTAssertEqual(preferences.load().order, [])
    }

    func testEditorRejectsChangedScopeAndInvalidatedSession() {
        var edit = ScoutDockEditSession(snapshot: preferences.load())
        edit.remove(.guardian)
        selection = .init(scope: "endpoint-b-account-b", accountGeneration: 2)
        XCTAssertFalse(edit.commit(using: preferences))
        XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)
        edit.invalidate()
        selection = .init(scope: "endpoint-a-account-a", accountGeneration: 1)
        XCTAssertFalse(edit.commit(using: preferences))
        XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)
    }

    override func setUpWithError() throws {
        defaults = try XCTUnwrap(UserDefaults(suiteName: suiteName))
        selection = .init(scope: "endpoint-a-account-a", accountGeneration: 1)
    }

    override func tearDown() {
        defaults?.removePersistentDomain(forName: suiteName)
        super.tearDown()
    }

    func testMissingCorruptAndWhollyIneligiblePreferencesUseDefaults() {
        XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)

        defaults.set("not data", forKey: key(for: selection!))
        XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)

        for payload in ["garbage", "[null]", #"["feed","spaces","documents"]"#] {
            defaults.set(Data(payload.utf8), forKey: key(for: selection!))
            XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)
        }
    }

    func testValidOrderDropsDuplicatesAndUnavailableIdentities() throws {
        defaults.set(Data(#"["library","feed","library","projects","documents","guardian"]"#.utf8),
                     forKey: key(for: selection!))
        XCTAssertEqual(preferences.load().order, [.library, .projects, .guardian])

        XCTAssertTrue(preferences.save([.library, .projects, .library], from: preferences.load()))
        let encoded = try XCTUnwrap(defaults.data(forKey: key(for: selection!)))
        XCTAssertEqual(try JSONDecoder().decode([String].self, from: encoded), ["library", "projects"])
    }

    func testSavedOrderReadsBackAfterStoreReconstructionAndEmptyIsIntentional() {
        let firstStore = preferences
        XCTAssertTrue(firstStore.save([.library, .guardian], from: firstStore.load()))
        XCTAssertEqual(preferences.load().order, [.library, .guardian])

        XCTAssertTrue(preferences.save([], from: preferences.load()))
        XCTAssertEqual(preferences.load().order, [])
    }

    func testEndpointAndAccountScopesRemainIndependent() {
        let accountA = preferences
        XCTAssertTrue(accountA.save([.projects], from: accountA.load()))

        selection = .init(scope: "endpoint-a-account-b", accountGeneration: 1)
        XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)
        XCTAssertTrue(preferences.save([.library], from: preferences.load()))

        selection = .init(scope: "endpoint-b-account-a", accountGeneration: 1)
        XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)

        selection = .init(scope: "endpoint-a-account-a", accountGeneration: 1)
        XCTAssertEqual(preferences.load().order, [.projects])
        selection = .init(scope: "endpoint-a-account-b", accountGeneration: 1)
        XCTAssertEqual(preferences.load().order, [.library])
    }

    func testProductionThreadActionScopeSeparatesEndpointAndAccountWithoutStoringCredentials() throws {
        let endpointA = profile("https://node-a.example/vault")
        let endpointB = profile("https://node-b.example/vault", id: endpointA.id)
        var activeContext = try remoteContext(endpointA, user: "account-a", token: "session-secret-a")
        var generation = 3
        let store = ScoutDockPreferences(defaults: defaults) {
            let capturedContext = activeContext
            let capturedGeneration = generation
            let selection = ScoutDockPreferences.Selection(scope: capturedContext.scope,
                                                            accountGeneration: capturedGeneration)
            return (selection, {
                generation == capturedGeneration && activeContext.isCurrent(capturedContext)
            })
        }

        XCTAssertTrue(store.save([.projects], from: store.load()))
        let storedKeys = defaults.dictionaryRepresentation().keys.filter { $0.hasPrefix("scout.dock.order.v1.") }
        XCTAssertEqual(storedKeys.count, 1)
        XCTAssertFalse(storedKeys.joined().contains("session-secret-a"))
        XCTAssertFalse(String(data: defaults.data(forKey: storedKeys[0])!, encoding: .utf8)!.contains("session-secret-a"))

        activeContext = try remoteContext(endpointA, user: "account-b", token: "session-secret-b")
        XCTAssertEqual(store.load().order, ScoutDockShortcut.defaultOrder)
        XCTAssertTrue(store.save([.library], from: store.load()))

        activeContext = try remoteContext(endpointB, user: "account-a", token: "session-secret-c")
        XCTAssertEqual(store.load().order, ScoutDockShortcut.defaultOrder)

        activeContext = try remoteContext(endpointA, user: "account-a", token: "rotated-session")
        XCTAssertEqual(store.load().order, [.projects])
        let beforeGenerationChange = store.load()
        generation += 1
        XCTAssertFalse(store.save([], from: beforeGenerationChange))
    }

    func testStaleScopeOrGenerationCannotCommit() {
        let captured = preferences.load()
        selection = .init(scope: "endpoint-b-account-a", accountGeneration: 1)
        XCTAssertFalse(preferences.save([], from: captured))
        XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)

        selection = .init(scope: "endpoint-a-account-a", accountGeneration: 2)
        XCTAssertFalse(preferences.save([], from: captured))
        XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)
    }

    func testMissingAuthenticatedScopeUsesDefaultsAndCannotSave() {
        let authenticated = preferences.load()
        XCTAssertTrue(preferences.save([.library], from: authenticated))

        selection = nil
        let unscoped = preferences.load()
        XCTAssertEqual(unscoped.order, ScoutDockShortcut.defaultOrder)
        XCTAssertFalse(preferences.save([], from: unscoped))
        XCTAssertFalse(preferences.save([], from: authenticated))

        selection = authenticated.selection
        XCTAssertEqual(preferences.load().order, [.library])
    }

    private func key(for selection: ScoutDockPreferences.Selection) -> String {
        "scout.dock.order.v1." + selection.scope
    }

    private func profile(_ url: String, id: UUID = UUID()) -> ScoutEndpointProfile {
        ScoutEndpointProfile(id: id, name: "Fixture", baseURL: url, transportType: .tailscale,
                             authenticationState: .unconfigured, validationState: .reachable,
                             lastConnectedAt: nil, authenticationMode: .remoteSession)
    }

    private func remoteContext(_ profile: ScoutEndpointProfile, user: String, token: String) throws -> ScoutThreadActionContext {
        let session = ScoutAccountSession(token: token, userID: user,
                                          expiresAt: Date().addingTimeInterval(3600), profileID: profile.id,
                                          origin: try ScoutAccessOAuth.origin(for: profile))
        return try ScoutThreadActionContext(endpoint: profile, accountSession: session)
    }
}
