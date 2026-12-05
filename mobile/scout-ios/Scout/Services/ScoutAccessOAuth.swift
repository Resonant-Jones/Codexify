import Foundation
import CryptoKit
import Security

// Access admits requests through ingress. This credential is never a Guardian account session.
enum ScoutAccessOAuthError: Error {
    case unsupportedConnection, invalidCallback, rejectedAuthorization, invalidResponse
    case expiredCredential, superseded, randomGenerationFailed
}

struct ScoutAirAccountConfiguration: Decodable, Equatable {
    let resource: String
    let issuer: String
    let client_id: String
    let audience: String

    static let current = configured(Bundle.main.infoDictionary ?? [:])

    static func configured(_ values: [String: Any]) -> Self? {
        guard values["ScoutAirAccountsEnabled"] as? String == "1",
              let issuer = values["ScoutAirAccessIssuer"] as? String,
              let url = URL(string: issuer), let host = url.host,
              host.range(of: #"^[a-z0-9-]+(?:\.[a-z0-9-]+)+$"#, options: .regularExpression) != nil,
              issuer == "https://" + host,
              let clientID = values["ScoutAirAccessClientID"] as? String,
              UUID(uuidString: clientID)?.uuidString.lowercased() == clientID,
              clientID != ScoutAccessOAuth.clientID,
              let audience = values["ScoutAirAccessAudience"] as? String,
              audience.range(of: #"^[0-9a-f]{64}$"#, options: .regularExpression) != nil,
              audience != "c8cee0fe30547bc752dcbf295fac2a734657668fe6238df8a782e5e9b7bc1b51" else {
            return nil
        }
        return Self(resource: ScoutServerPreset.air.url.absoluteString, issuer: issuer,
                    client_id: clientID, audience: audience)
    }

    static func isAir(_ profile: ScoutEndpointProfile) -> Bool {
        (try? ScoutAccessOAuth.origin(for: profile)) == ScoutServerPreset.air.url.absoluteString
    }

    static func applies(to profile: ScoutEndpointProfile) -> Bool {
        current != nil && profile.authenticationMode == .remoteSession
            && isAir(profile) && ScoutAccessOAuth.isRootEndpoint(profile)
    }

    static func configurationRequest(
        profile: ScoutEndpointProfile, ingress: ScoutAccessOAuth.Credential
    ) throws -> URLRequest {
        guard applies(to: profile), ingress.expiresAt > Date() else {
            throw ScoutAccessOAuthError.unsupportedConnection
        }
        var request = URLRequest(url: configurationURL)
        request.setValue("Bearer " + ingress.accessToken, forHTTPHeaderField: "Authorization")
        request.timeoutInterval = 10
        return request
    }

    private static var configurationURL: URL {
        ScoutServerPreset.air.url.appendingPathComponent("api/auth/scout/air-configuration")
            .appending(queryItems: [URLQueryItem(name: "native", value: "1")])
    }

    static func validateConfiguration(_ data: Data, response: URLResponse) throws {
        guard let current, let http = response as? HTTPURLResponse, http.statusCode == 200,
              http.url == configurationURL,
              try JSONDecoder().decode(Self.self, from: data) == current else {
            throw ScoutAccessOAuthError.unsupportedConnection
        }
    }
}

struct ScoutAccessOAuth {
    static let resource = ScoutServerPreset.preview.url
    static let issuer = URL(string: "https://resonant-constructs.cloudflareaccess.com")!
    static let callback = URL(string: "ai.resonantconstructs.codexify.scout://access-callback")!
    // Public registration metadata; no client secret exists.
    static let clientID = "53bc5fc5-aba1-4b4e-8541-30772ce12c20"
    static let authorizationEndpoint = issuer.appendingPathComponent("cdn-cgi/access/oauth/authorization")
    static let tokenEndpoint = issuer.appendingPathComponent("cdn-cgi/access/oauth/token")
    static let revocationEndpoint = issuer.appendingPathComponent("cdn-cgi/access/oauth/revoke")

    static func origin(for profile: ScoutEndpointProfile) throws -> String {
        let normalized = profile.baseURL.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let url = URL(string: normalized), url.scheme?.lowercased() == "https",
              let host = url.host, !host.isEmpty, url.user == nil, url.password == nil,
              url.query == nil, url.fragment == nil else {
            throw ScoutAccessOAuthError.unsupportedConnection
        }
        return "https://\(host.lowercased())" + ((url.port == nil || url.port == 443) ? "" : ":\(url.port!)")
    }

    static func requireHosted(_ profile: ScoutEndpointProfile) throws {
        guard profile.authenticationMode == .remoteSession,
              supportsAccountSignIn(profile) else {
            throw ScoutAccessOAuthError.unsupportedConnection
        }
    }

    static func isRootEndpoint(_ profile: ScoutEndpointProfile) -> Bool {
        let url = URL(string: profile.baseURL.trimmingCharacters(in: .whitespacesAndNewlines))
        return url?.path.isEmpty == true || url?.path == "/"
    }

    static func supportsAccountSignIn(_ profile: ScoutEndpointProfile) -> Bool {
        ((try? origin(for: profile)) == resource.absoluteString && isRootEndpoint(profile))
            || ScoutAirAccountConfiguration.applies(to: profile)
    }

    static func hostedProfile(preserving profile: ScoutEndpointProfile?) -> ScoutEndpointProfile {
        ScoutEndpointProfile(id: profile?.id ?? UUID(), name: "Hosted Codexify",
            baseURL: resource.absoluteString, transportType: .custom,
            authenticationState: .unconfigured, validationState: .unconfigured,
            lastConnectedAt: nil, authenticationMode: .remoteSession)
    }

    struct Registration {
        let resource: URL
        let clientID: String
        var issuer: URL = ScoutAccessOAuth.issuer

        var authorizationEndpoint: URL { issuer.appendingPathComponent("cdn-cgi/access/oauth/authorization") }
        var tokenEndpoint: URL { issuer.appendingPathComponent("cdn-cgi/access/oauth/token") }
        var revocationEndpoint: URL { issuer.appendingPathComponent("cdn-cgi/access/oauth/revoke") }
    }

    static func registration(for profile: ScoutEndpointProfile) throws -> Registration {
        if ScoutAirAccountConfiguration.applies(to: profile), let air = ScoutAirAccountConfiguration.current,
           let issuer = URL(string: air.issuer) {
            return Registration(resource: ScoutServerPreset.air.url, clientID: air.client_id, issuer: issuer)
        }
        if ScoutAirAccountConfiguration.isAir(profile), isRootEndpoint(profile),
           profile.authenticationMode == .localAPIKey {
            return Registration(resource: ScoutServerPreset.air.url,
                                clientID: "4feb2317-5991-4335-b3a9-e6487891c9f0")
        }
        try requireHosted(profile)
        return previewRegistration
    }

    private static let previewRegistration = Registration(resource: resource, clientID: clientID)

    static func credentialAccount(for profile: ScoutEndpointProfile) throws -> String {
        var scope = profile.id.uuidString + "|" + (try origin(for: profile))
        if ScoutAirAccountConfiguration.applies(to: profile), let air = ScoutAirAccountConfiguration.current {
            scope += "|" + air.issuer + "|" + air.client_id + "|" + air.audience
        }
        return "access-oauth." + base64URL(Data(SHA256.hash(data: Data(scope.utf8))))
    }

    static func randomValue() throws -> String {
        var bytes = [UInt8](repeating: 0, count: 32)
        guard SecRandomCopyBytes(kSecRandomDefault, bytes.count, &bytes) == errSecSuccess else {
            throw ScoutAccessOAuthError.randomGenerationFailed
        }
        return base64URL(Data(bytes))
    }

    static func base64URL(_ data: Data) -> String {
        data.base64EncodedString().replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
    }

    struct Attempt {
        private let verifier: String
        private let state: String
        private let registration: Registration
        private var consumed = false

        init(
            profile: ScoutEndpointProfile,
            randomValue: () throws -> String = ScoutAccessOAuth.randomValue
        ) throws {
            registration = try ScoutAccessOAuth.registration(for: profile)
            var candidate: String
            var challenge: String
            // Cloudflare Access can reject challenges that begin with "-" or "_".
            repeat {
                candidate = try randomValue()
                challenge = Self.codeChallenge(for: candidate)
            } while challenge.hasPrefix("-") || challenge.hasPrefix("_")
            verifier = candidate
            state = try randomValue()
        }

        private static func codeChallenge(for verifier: String) -> String {
            base64URL(Data(SHA256.hash(data: Data(verifier.utf8))))
        }

        // Deterministic input is used only by protocol regression tests.
        init(verifier: String, state: String, registration: Registration = ScoutAccessOAuth.previewRegistration) {
            self.registration = registration
            self.verifier = verifier
            self.state = state
        }

        var authorizationURL: URL {
            var url = URLComponents(url: registration.authorizationEndpoint, resolvingAgainstBaseURL: false)!
            url.queryItems = [
                URLQueryItem(name: "response_type", value: "code"),
                URLQueryItem(name: "client_id", value: registration.clientID),
                URLQueryItem(name: "redirect_uri", value: callback.absoluteString),
                URLQueryItem(name: "resource", value: registration.resource.absoluteString),
                URLQueryItem(name: "state", value: state),
                URLQueryItem(name: "code_challenge_method", value: "S256"),
                URLQueryItem(name: "code_challenge", value: Self.codeChallenge(for: verifier))
            ]
            return url.url!
        }

        mutating func exchangeRequest(callbackURL: URL) throws -> URLRequest {
            guard !consumed else { throw ScoutAccessOAuthError.invalidCallback }
            consumed = true
            guard let url = URLComponents(url: callbackURL, resolvingAgainstBaseURL: false),
                  url.scheme == callback.scheme, url.host == callback.host,
                  url.path.isEmpty, url.port == nil, url.user == nil, url.password == nil,
                  url.fragment == nil else { throw ScoutAccessOAuthError.invalidCallback }
            let items = url.queryItems ?? []
            func value(_ name: String) -> String? {
                let matches = items.filter { $0.name == name }
                return matches.count == 1 ? matches[0].value : nil
            }
            guard value("state") == state else { throw ScoutAccessOAuthError.invalidCallback }
            guard !items.contains(where: { $0.name == "error" }),
                  let code = value("code"), !code.isEmpty else { throw ScoutAccessOAuthError.rejectedAuthorization }
            return formRequest(url: registration.tokenEndpoint, fields: [
                "grant_type": "authorization_code", "client_id": registration.clientID,
                "redirect_uri": callback.absoluteString, "code": code,
                "code_verifier": verifier, "resource": registration.resource.absoluteString
            ])
        }
    }

    static func formRequest(url: URL, fields: [String: String]) -> URLRequest {
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        let allowed = CharacterSet(charactersIn: "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._~")
        request.httpBody = Data(fields.keys.sorted().map {
            $0.addingPercentEncoding(withAllowedCharacters: allowed)! + "=" + fields[$0]!.addingPercentEncoding(withAllowedCharacters: allowed)!
        }.joined(separator: "&").utf8)
        return request
    }

    static func refreshRequest(credential: Credential, profile: ScoutEndpointProfile) throws -> URLRequest {
        let registration = try registration(for: profile)
        guard let token = credential.refreshToken, !token.isEmpty else {
            throw ScoutAccessOAuthError.expiredCredential
        }
        var request = formRequest(url: registration.tokenEndpoint, fields: [
            "grant_type": "refresh_token", "client_id": registration.clientID,
            "refresh_token": token, "resource": registration.resource.absoluteString
        ])
        request.timeoutInterval = 15
        return request
    }

    struct Credential: Codable {
        let accessToken: String
        let refreshToken: String?
        let expiresAt: Date

        static func decode(_ data: Data, now: Date = Date(), retainingRefreshToken: String? = nil) throws -> Self {
            struct Response: Decodable {
                let access_token: String
                let token_type: String
                let expires_in: Double
                let refresh_token: String?
            }
            let response = try JSONDecoder().decode(Response.self, from: data)
            guard response.token_type.lowercased() == "bearer", !response.access_token.isEmpty,
                  response.expires_in.isFinite, response.expires_in > 0 else {
                throw ScoutAccessOAuthError.invalidResponse
            }
            guard response.refresh_token == nil || response.refresh_token?.isEmpty == false else {
                throw ScoutAccessOAuthError.invalidResponse
            }
            return Self(accessToken: response.access_token, refreshToken: response.refresh_token ?? retainingRefreshToken,
                        expiresAt: now.addingTimeInterval(response.expires_in))
        }
    }
}

// No credential-bearing request may redirect to another URL, even on the same origin.
final class ScoutAuthNoRedirect: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}
