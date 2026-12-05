#if canImport(UIKit)
import UIKit
import AuthenticationServices
import SwiftUI

enum AirDiagnosticStage: String {
    case started = "Attempt started"
    case ingressBrowser = "Ingress browser started"
    case ingressCallback = "Ingress callback received"
    case ingressQualified = "Ingress configuration verified"
    case handoffLogin = "Guardian login path requested"
    case statePresent = "Guardian state key present"
    case challengePresent = "Guardian challenge key present"
    case guardianBrowser = "Guardian browser started"
    case guardianCallback = "Guardian callback received"
    case signedIn = "Account session stored after protected read"
    case ingressStopped = "Ingress stage stopped"
    case guardianStopped = "Guardian stage stopped"
}

@MainActor
final class AirDiagnostic: ObservableObject {
    static let shared = AirDiagnostic()
    @Published private(set) var stages: [AirDiagnosticStage] = []
    private var file: URL {
        FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("scout-air-stage-markers.txt")
    }
    func begin() {
        stages = []
        mark(.started)
    }
    func mark(_ stage: AirDiagnosticStage) {
        guard stage == .started || !stages.isEmpty else { return }
        guard !stages.contains(stage) else { return }
        stages.append(stage)
        let markers = stages.map(\.rawValue).joined(separator: "\n")
        try? Data(markers.utf8).write(to: file, options: [.atomic, .completeFileProtection])
    }
}

@MainActor
final class ScoutAccessSignIn: NSObject, ObservableObject, ASWebAuthenticationPresentationContextProviding {
    @Published private(set) var isWorking = false
    @Published private(set) var message: String?
    @Published private(set) var airReadVerified = false
    private var browser: ASWebAuthenticationSession?
    private var operation: UUID?
    private let store = ScoutAccessCredentialStore()

    private func networkSession() -> URLSession {
        let config = URLSessionConfiguration.ephemeral
        config.httpShouldSetCookies = false
        config.httpCookieStorage = nil
        config.urlCredentialStorage = nil
        config.timeoutIntervalForRequest = 20
        return URLSession(configuration: config, delegate: ScoutAuthNoRedirect(), delegateQueue: nil)
    }

    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor {
        UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
            .flatMap(\.windows).first(where: \.isKeyWindow) ?? ASPresentationAnchor()
    }

    func cancel() {
        operation = nil
        browser?.cancel()
        browser = nil
        isWorking = false
        message = nil
        airReadVerified = false
    }

    func restoreStatus(profile: ScoutEndpointProfile) {
        guard !isWorking, message == nil else { return }
        do {
            guard let credential = try store.load(for: profile) else {
                message = "No ingress credential is stored for this connection. Authorize hosted ingress to continue."
                return
            }
            if ScoutAirAccountConfiguration.isAir(profile), profile.authenticationMode == .localAPIKey {
                message = "This Air profile has a saved Cloudflare credential."
                return
            }
            message = credential.expiresAt > Date()
                ? "Ingress credential is stored in Keychain. Check stored ingress to qualify admission. Guardian account-session handoff is still required."
                : "Stored ingress authorization has expired. Check stored ingress to renew the existing grant, or authorize again. Guardian account-session handoff is still required."
        } catch {
            message = "Could not read this connection's ingress credential from Keychain."
        }
    }

    private func qualify(credential: ScoutAccessOAuth.Credential, profile: ScoutEndpointProfile,
                         session: URLSession, identity: UUID) async throws {
        if ScoutAirAccountConfiguration.applies(to: profile) {
            let request = try ScoutAirAccountConfiguration.configurationRequest(profile: profile, ingress: credential)
            let (data, response) = try await session.data(for: request)
            guard operation == identity else { throw ScoutAccessOAuthError.superseded }
            try ScoutAirAccountConfiguration.validateConfiguration(data, response: response)
            AirDiagnostic.shared.mark(.ingressQualified)
            message = "Air ingress verified. Continue to Guardian account sign-in."
            return
        }
        let registration = try ScoutAccessOAuth.registration(for: profile)
        var url = URLComponents(url: registration.resource.appendingPathComponent("api/chat/threads"),
                                resolvingAgainstBaseURL: false)!
        url.queryItems = [URLQueryItem(name: "limit", value: "1")]
        var probe = URLRequest(url: url.url!)
        probe.setValue("application/json", forHTTPHeaderField: "Accept")
        probe.setValue("Bearer \(credential.accessToken)", forHTTPHeaderField: "Authorization")
        let (data, response) = try await session.data(for: probe)
        guard operation == identity else { throw ScoutAccessOAuthError.superseded }
        guard let http = response as? HTTPURLResponse else { throw ScoutAccessOAuthError.invalidResponse }
        if ScoutAirAccountConfiguration.isAir(profile) {
            let payload = try? JSONSerialization.jsonObject(with: data) as? [String: Any]
            airReadVerified = http.statusCode == 200 && payload?["threads"] is [Any]
            message = airReadVerified ? "Connected to Guardian on the MacBook Air."
                : "Guardian on the Air could not be verified (HTTP \(http.statusCode))."
        } else {
            message = ScoutIngressQualification(response: http).message(response: http)
        }
    }

    func checkStoredIngress(profile: ScoutEndpointProfile) async {
        guard !isWorking else { return }
        let identity = UUID()
        operation = identity
        isWorking = true
        airReadVerified = false
        message = "Checking this connection's stored ingress authorization…"
        defer { if operation == identity { isWorking = false } }
        do {
            guard try store.load(for: profile) != nil else {
                message = "No ingress credential is stored for this connection. Authorize hosted ingress to continue."
                return
            }
            let credential = try await ScoutIngressRenewal.shared.credential(for: profile)
            guard operation == identity else { throw ScoutAccessOAuthError.superseded }
            let session = networkSession()
            defer { session.invalidateAndCancel() }
            try await qualify(credential: credential, profile: profile, session: session, identity: identity)
        } catch {
            guard operation == identity else { return }
            message = "Stored ingress qualification did not finish. No Guardian account session was issued."
        }
    }

    func ensureAuthorized(profile: ScoutEndpointProfile) async -> Bool {
        if ScoutAirAccountConfiguration.applies(to: profile) {
            AirDiagnostic.shared.begin()
            await signIn(profile: profile)
            return AirDiagnostic.shared.stages.contains(.ingressQualified)
        }
        do {
            _ = try await ScoutIngressRenewal.shared.credential(for: profile)
            message = "A hosted credential is available for this connection."
            return true
        } catch {
            await signIn(profile: profile)
            guard let credential = try? store.load(for: profile) else { return false }
            return credential.expiresAt > Date().addingTimeInterval(30)
        }
    }

    private func authorize(_ url: URL, freshAirSession: Bool) async throws -> URL {
        try await withCheckedThrowingContinuation { continuation in
            let session = ASWebAuthenticationSession(url: url, callbackURLScheme: ScoutAccessOAuth.callback.scheme) { callback, error in
                if let callback, error == nil {
                    continuation.resume(returning: callback)
                } else {
                    continuation.resume(throwing: ScoutAccessOAuthError.rejectedAuthorization)
                }
            }
            session.presentationContextProvider = self
            session.prefersEphemeralWebBrowserSession = freshAirSession
            browser = session
            if !session.start() {
                browser = nil
                continuation.resume(throwing: ScoutAccessOAuthError.rejectedAuthorization)
            } else if freshAirSession {
                AirDiagnostic.shared.mark(.ingressBrowser)
            }
        }
    }

    func signIn(profile: ScoutEndpointProfile) async {
        guard !isWorking else { return }
        let identity = UUID()
        operation = identity
        isWorking = true
        airReadVerified = false
        message = "Continue in the system browser to sign in to Cloudflare Access."
        let diagnostic = ScoutAirAccountConfiguration.applies(to: profile)
        var failureStage = "System-browser authorization"
        defer {
            if operation == identity { isWorking = false; browser = nil }
        }
        do {
            var attempt = try ScoutAccessOAuth.Attempt(profile: profile)
            let callback = try await authorize(attempt.authorizationURL, freshAirSession: diagnostic)
            guard operation == identity else { throw ScoutAccessOAuthError.superseded }
            if diagnostic { AirDiagnostic.shared.mark(.ingressCallback) }
            failureStage = "Callback validation"
            let request = try attempt.exchangeRequest(callbackURL: callback)
            failureStage = "PKCE token exchange"
            let session = networkSession()
            defer { session.invalidateAndCancel() }
            let (data, response) = try await session.data(for: request)
            guard operation == identity else { throw ScoutAccessOAuthError.superseded }
            guard let http = response as? HTTPURLResponse else { throw ScoutAccessOAuthError.invalidResponse }
            guard http.statusCode == 200 else {
                failureStage = "PKCE token exchange returned HTTP \(http.statusCode)" + diagnosticRay(http)
                throw ScoutAccessOAuthError.invalidResponse
            }
            failureStage = "Token validation and Keychain storage"
            let credential = try ScoutAccessOAuth.Credential.decode(data)
            try store.save(credential, for: profile)
            message = "Ingress credential stored in Keychain. Checking the separate Guardian boundary…"
            failureStage = "Protected API qualification"
            try await qualify(credential: credential, profile: profile, session: session, identity: identity)
        } catch {
            guard operation == identity else { return }
            // Never display raw callback URLs, response bodies, or system errors containing credential material.
            if diagnostic { AirDiagnostic.shared.mark(.ingressStopped) }
            message = failureStage + " did not finish. Try signing in again."
        }
    }

    private func diagnosticRay(_ response: HTTPURLResponse) -> String {
        guard let ray = response.value(forHTTPHeaderField: "CF-Ray"),
              ray.count <= 64, ray.allSatisfy({ $0.isASCII && ($0.isLetter || $0.isNumber || $0 == "-") }) else { return "" }
        return " (Cloudflare Ray " + ray + ")"
    }

    func revoke(profile: ScoutEndpointProfile) async {
        guard !isWorking else { return }
        let identity = UUID()
        operation = identity
        isWorking = true
        defer { if operation == identity { isWorking = false } }
        do {
            guard let credential = try store.load(for: profile) else {
                message = "No ingress credential is stored for this connection."
                return
            }
            let session = networkSession()
            defer { session.invalidateAndCancel() }
            let registration = try ScoutAccessOAuth.registration(for: profile)
            let token = credential.refreshToken ?? credential.accessToken
            let request = ScoutAccessOAuth.formRequest(url: registration.revocationEndpoint,
                fields: ["client_id": registration.clientID, "token": token,
                         "token_type_hint": credential.refreshToken == nil ? "access_token" : "refresh_token"])
            let (_, response) = try await session.data(for: request)
            guard operation == identity else { return }
            guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
                message = "Ingress revocation was not confirmed. The credential remains in Keychain; retry."
                return
            }
            try store.delete(for: profile)
            airReadVerified = false
            message = "Ingress revocation accepted; connection credential removed from Keychain. Guardian logout is a separate operation."
        } catch {
            guard operation == identity else { return }
            message = "Ingress revocation did not finish. Retry; no remote revocation is claimed."
        }
    }
}
#endif
