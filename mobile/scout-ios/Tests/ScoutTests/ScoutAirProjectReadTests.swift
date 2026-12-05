import Foundation
import XCTest
@testable import Scout

final class ScoutAirProjectReadTests: XCTestCase {
    private let air = ScoutEndpointProfile(
        id: UUID(), name: "Air fixture", baseURL: "https://air.codexify.space",
        transportType: .custom, authenticationState: .unconfigured, validationState: .unconfigured,
        lastConnectedAt: nil, authenticationMode: .remoteSession
    )

    func testOnlyTheProjectCollectionGETIsAdmitted() {
        XCTAssertTrue(ScoutRequestAuthentication.allowsAirAccountRequest(method: "GET", path: "/api/projects"))
        for method in ["POST", "PATCH", "PUT", "DELETE", "HEAD"] {
            XCTAssertFalse(ScoutRequestAuthentication.allowsAirAccountRequest(method: method, path: "/api/projects"))
        }
        for path in ["/projects", "/api/projects/", "/api/%70rojects", "/api/projects/31", "/api/projects-other"] {
            XCTAssertFalse(ScoutRequestAuthentication.allowsAirAccountRequest(method: "GET", path: path))
        }
    }

    func testProjectReadRequiresAirRegistrationAndSeparateCredentials() throws {
        var request = URLRequest(url: ScoutServerPreset.air.url.appendingPathComponent("api/projects"))
        let account = ScoutAccountSession(token: "fixture-account", userID: "fixture-owner", expiresAt: .distantFuture,
                                          profileID: air.id, origin: air.baseURL)
        let ingress = ScoutAccessOAuth.Credential(accessToken: "oauth:fixture", refreshToken: nil, expiresAt: .distantFuture)
        request.setValue("stale-key", forHTTPHeaderField: "X-API-Key")
        if ScoutAirAccountConfiguration.current == nil {
            XCTAssertThrowsError(try ScoutRequestAuthentication.apply(to: &request, endpoint: air, apiKey: "unused",
                                                                       accountSession: account, ingress: ingress)) {
                XCTAssertEqual($0 as? ScoutRequestAuthenticationError, .unsupportedRemoteSession)
            }
            XCTAssertNil(request.value(forHTTPHeaderField: "Authorization"))
            XCTAssertNil(request.value(forHTTPHeaderField: "X-Guardian-Account-Session"))
        } else {
            try ScoutRequestAuthentication.apply(to: &request, endpoint: air, apiKey: "unused",
                                                 accountSession: account, ingress: ingress)
            XCTAssertEqual(request.value(forHTTPHeaderField: "Authorization"), "Bearer oauth:fixture")
            XCTAssertEqual(request.value(forHTTPHeaderField: "X-Guardian-Account-Session"), account.token)
        }
        XCTAssertNil(request.value(forHTTPHeaderField: "X-API-Key"))
        XCTAssertNil(request.value(forHTTPHeaderField: "X-Guardian-Key"))
    }

    func testProjectReadRejectsAnotherOriginBeforeAttachingCredentials() async throws {
        var request = URLRequest(url: ScoutAccessOAuth.resource.appendingPathComponent("api/projects"))
        do {
            try await ScoutRequestAuthentication.prepare(to: &request, endpoint: air, apiKey: "unused")
            XCTFail("Air credentials must stay on the selected origin")
        } catch {
            XCTAssertEqual(error as? ScoutRequestAuthenticationError, .wrongConnection)
        }
        XCTAssertNil(request.value(forHTTPHeaderField: "Authorization"))
        XCTAssertNil(request.value(forHTTPHeaderField: "X-Guardian-Account-Session"))
        XCTAssertNil(request.value(forHTTPHeaderField: "X-API-Key"))
    }

    func testNoncanonicalProjectURLsStayOutsideTheRegisteredAirScope() throws {
        for path in ["/api/projects/", "/api/%70rojects", "/api/projects/31"] {
            var request = URLRequest(url: try XCTUnwrap(URL(string: air.baseURL + path)))
            XCTAssertThrowsError(try ScoutRequestAuthentication.apply(to: &request, endpoint: air, apiKey: "unused")) {
                let expected: ScoutRequestAuthenticationError = ScoutAirAccountConfiguration.current == nil
                    ? .unsupportedRemoteSession : .airReadOnly
                XCTAssertEqual($0 as? ScoutRequestAuthenticationError, expected)
            }
            XCTAssertNil(request.value(forHTTPHeaderField: "X-Guardian-Account-Session"))
            XCTAssertNil(request.value(forHTTPHeaderField: "X-API-Key"))
        }
    }
}
