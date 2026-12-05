import Foundation
import XCTest
@testable import Scout

final class ScoutAirAccountsTests: XCTestCase {
    private func profile(_ origin: String = "https://air.codexify.space", id: UUID = UUID()) -> ScoutEndpointProfile {
        ScoutEndpointProfile(id: id, name: "Fixture", baseURL: origin, transportType: .custom,
            authenticationState: .unconfigured, validationState: .unconfigured,
            lastConnectedAt: nil, authenticationMode: .remoteSession)
    }

    func testConfigurationRequiresExplicitAirRegistration() throws {
        let values = [
            "ScoutAirAccountsEnabled": "1",
            "ScoutAirAccessIssuer": "https://air-access.example.test",
            "ScoutAirAccessClientID": UUID().uuidString.lowercased(),
            "ScoutAirAccessAudience": String(repeating: "a", count: 64),
        ]
        let configured = try XCTUnwrap(ScoutAirAccountConfiguration.configured(values))
        XCTAssertEqual(configured.resource, ScoutServerPreset.air.url.absoluteString)
        XCTAssertEqual(configured.issuer, values["ScoutAirAccessIssuer"])
        for (key, value) in [
            ("ScoutAirAccountsEnabled", ""),
            ("ScoutAirAccessIssuer", "http://air-access.example.test"),
            ("ScoutAirAccessClientID", ScoutAccessOAuth.clientID),
            ("ScoutAirAccessAudience", ""),
        ] {
            var invalid = values
            invalid[key] = value
            XCTAssertNil(ScoutAirAccountConfiguration.configured(invalid))
        }
    }

    func testAirCallbackAndExchangeStayOnTheSelectedResource() throws {
        let air = ScoutServerPreset.air.url
        let state = String(repeating: "s", count: 43)
        var attempt = ScoutAccountHandoffAttempt(verifier: String(repeating: "v", count: 43), state: state, resource: air)
        XCTAssertEqual(attempt.browserURL.host, air.host)
        XCTAssertEqual(attempt.browserURL.path, "/login")
        let code = String(repeating: "c", count: 43)
        let callback = try XCTUnwrap(URL(string: "\(ScoutAccessOAuth.callback.absoluteString)?code=\(code)&state=\(state)"))
        let ingress = ScoutAccessOAuth.Credential(accessToken: "synthetic-air-ingress", refreshToken: nil, expiresAt: .distantFuture)
        let request = try attempt.exchangeRequest(callback: callback, ingress: ingress)
        XCTAssertEqual(request.url, air.appendingPathComponent("api/auth/scout/exchange"))
        XCTAssertNil(request.value(forHTTPHeaderField: "X-Guardian-Account-Session"))
        XCTAssertThrowsError(try attempt.exchangeRequest(callback: callback, ingress: ingress))
    }

    func testSavedAirAccountSelectionSurvivesRelaunchAndRevokesLocallyByAccount() throws {
        let air = profile()
        let otherProfile = profile()
        let preview = profile("https://preview.codexify.space", id: air.id)
        let suite = "ScoutAirAccountsTests.\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        var items: [String: Data] = [:]
        let persistence = ScoutAccountSessionStore.AirPersistence(read: { items[$0] }, write: { items[$0] = $1 })
        func store() -> ScoutAccountSessionStore {
            ScoutAccountSessionStore(airPersistence: persistence, defaults: defaults)
        }
        let first = ScoutAccountSession(token: "synthetic-first", userID: "first", expiresAt: .distantFuture,
            profileID: air.id, origin: air.baseURL)
        let second = ScoutAccountSession(token: "synthetic-second", userID: "second", expiresAt: .distantFuture,
            profileID: air.id, origin: air.baseURL)
        try store().save(first, for: air)
        try store().save(second, for: air)
        XCTAssertEqual(try store().load(for: air)?.userID, "second")
        XCTAssertEqual(try store().airAccountIDs(for: air), ["first", "second"])
        XCTAssertNil(try store().load(for: otherProfile))
        XCTAssertThrowsError(try store().selectAirAccount("first", for: preview))

        try store().selectAirAccount("first", for: air)
        XCTAssertEqual(try store().load(for: air)?.token, first.token)
        XCTAssertFalse(try store().delete(for: air, ifMatching: second.token))
        XCTAssertTrue(try store().delete(for: air, ifMatching: first.token))
        XCTAssertNil(try store().load(for: air))
        XCTAssertEqual(try store().airAccountIDs(for: air), ["second"])
        try store().selectAirAccount("second", for: air)
        XCTAssertEqual(try store().load(for: air)?.token, second.token)
    }

    func testAirAccountRoutesStayReadOnlyExceptLogout() {
        XCTAssertFalse(ScoutRequestAuthentication.allowsAirAccountRequest(method: "GET", path: "/api/auth/scout/profile"))
        for path in ["/api/projects", "/api/chat/threads", "/api/chat/42/messages"] {
            XCTAssertTrue(ScoutRequestAuthentication.allowsAirAccountRequest(method: "GET", path: path))
            XCTAssertFalse(ScoutRequestAuthentication.allowsAirAccountRequest(method: "POST", path: path))
        }
        XCTAssertTrue(ScoutRequestAuthentication.allowsAirAccountRequest(method: "POST", path: "/api/auth/logout"))
        XCTAssertFalse(ScoutRequestAuthentication.allowsAirAccountRequest(method: "POST", path: "/api/projects"))
    }
}
