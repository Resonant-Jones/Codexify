import Foundation
import CryptoKit

struct ScoutAccountHandoffAttempt {
    private let verifier: String
    private let state: String
    private var consumed = false
    let qualificationID: UUID?
    let resource: URL

    init(qualificationID: UUID? = nil, resource: URL = ScoutAccessOAuth.resource) throws {
        verifier = try ScoutAccessOAuth.randomValue(); state = try ScoutAccessOAuth.randomValue()
        self.qualificationID = qualificationID
        self.resource = resource
    }
    init(verifier: String, state: String, qualificationID: UUID? = nil,
         resource: URL = ScoutAccessOAuth.resource) {
        self.verifier = verifier; self.state = state; self.qualificationID = qualificationID
        self.resource = resource
    }

    var browserURL: URL {
        var url = URLComponents(url: resource.appendingPathComponent("login"), resolvingAgainstBaseURL: false)!
        url.queryItems = [URLQueryItem(name: "scout_state", value: state), URLQueryItem(name: "scout_challenge",
            value: ScoutAccessOAuth.base64URL(Data(SHA256.hash(data: Data(verifier.utf8)))))]
        if let qualificationID { url.queryItems!.append(URLQueryItem(name: "scout_attempt", value: qualificationID.uuidString.lowercased())) }
        return url.url!
    }

    mutating func exchangeRequest(callback: URL, ingress: ScoutAccessOAuth.Credential, now: Date = Date()) throws -> URLRequest {
        guard !consumed else { throw ScoutAccessOAuthError.invalidCallback }
        consumed = true
        guard ingress.expiresAt > now else { throw ScoutRequestAuthenticationError.ingressRequired }
        guard let url = URLComponents(url: callback, resolvingAgainstBaseURL: false),
              url.scheme == ScoutAccessOAuth.callback.scheme, url.host == ScoutAccessOAuth.callback.host,
              url.path.isEmpty, url.user == nil, url.password == nil, url.port == nil, url.fragment == nil else {
            throw ScoutAccessOAuthError.invalidCallback
        }
        let items = url.queryItems ?? []
        let codes = items.filter { $0.name == "code" }
        let states = items.filter { $0.name == "state" }
        guard items.count == 2, states.count == 1, states[0].value == state,
              codes.count == 1, let code = codes[0].value,
              code.count == 43, code.allSatisfy({ $0.isASCII && ($0.isLetter || $0.isNumber || $0 == "-" || $0 == "_") }) else {
            throw ScoutAccessOAuthError.invalidCallback
        }
        var request = URLRequest(url: resource.appendingPathComponent("api/auth/scout/exchange"))
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        request.setValue("Bearer \(ingress.accessToken)", forHTTPHeaderField: "Authorization")
        if let qualificationID { request.setValue(qualificationID.uuidString.lowercased(), forHTTPHeaderField: "X-Scout-Auth-Attempt") }
        request.timeoutInterval = 10
        request.httpBody = try JSONEncoder().encode(["code": code, "verifier": verifier])
        return request
    }

    static func decode(_ data: Data, profile: ScoutEndpointProfile, now: Date = Date()) throws -> ScoutAccountSession {
        struct Reply: Decodable { let token: String; let user_id: String; let expires_at: Double }
        let reply = try JSONDecoder().decode(Reply.self, from: data)
        guard reply.expires_at.isFinite else { throw ScoutRequestAuthenticationError.invalidSession }
        let session = ScoutAccountSession(token: reply.token, userID: reply.user_id,
            expiresAt: Date(timeIntervalSince1970: reply.expires_at), profileID: profile.id,
            origin: try ScoutAccessOAuth.origin(for: profile))
        try session.validate(for: profile, now: now)
        return session
    }
}

/// A single credential replay is scoped to the registered connection that revoked it.
enum ScoutHostedLogoutProof {
    enum Outcome: Equatable {
        case localOnly, revocationConfirmed, replayDenied, replayUnproven

        var message: String {
            let revoked = "Guardian revocation confirmed. Account session removed from this connection's Keychain."
            switch self {
            case .localOnly: return "Account session removed locally. Guardian revocation was not confirmed."
            case .revocationConfirmed: return revoked
            case .replayDenied: return revoked + " Guardian denied the protected replay after Access admission."
            case .replayUnproven: return revoked + " Protected replay denial remains unproven."
            }
        }
    }

    private static func preparedCredentials(in logout: URLRequest, resource: URL) throws -> (ingress: String, account: String) {
        let selectors = ["Cookie", "X-API-Key", "X-Guardian-Key", "X-User-Id", "X-Admin-Token",
                         "Host", "Proxy-Authorization", "Cf-Access-Jwt-Assertion"]
        guard logout.url == resource.appendingPathComponent("api/auth/logout"), logout.httpMethod == "POST",
              selectors.allSatisfy({ logout.value(forHTTPHeaderField: $0) == nil }),
              let ingress = logout.value(forHTTPHeaderField: "Authorization"), ingress.hasPrefix("Bearer "),
              let account = logout.value(forHTTPHeaderField: "X-Guardian-Account-Session") else {
            throw ScoutRequestAuthenticationError.wrongConnection
        }
        let bearer = ingress.dropFirst("Bearer ".count)
        func singleToken(_ token: Substring) -> Bool {
            !token.isEmpty && token.utf8.allSatisfy { (33...126).contains($0) && $0 != 44 }
        }
        guard singleToken(bearer), singleToken(account[...]), bearer != account else {
            throw ScoutRequestAuthenticationError.wrongConnection
        }
        return (ingress, account)
    }

    static func request(from logout: URLRequest, profile: ScoutEndpointProfile) throws -> URLRequest {
        try ScoutAccessOAuth.requireHosted(profile)
        let resource = try ScoutAccessOAuth.registration(for: profile).resource
        let credentials = try preparedCredentials(in: logout, resource: resource)
        var probe = URLRequest(url: resource.appendingPathComponent("api/chat/threads"),
                               cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 5)
        probe.httpMethod = "GET"
        probe.httpShouldHandleCookies = false
        probe.setValue(credentials.ingress, forHTTPHeaderField: "Authorization")
        probe.setValue(credentials.account, forHTTPHeaderField: "X-Guardian-Account-Session")
        return probe
    }

    // Preview marks admitted denials, including eligibility denials without an invalid-session marker.
    static func verifiedDenial(_ response: HTTPURLResponse) -> Bool {
        response.url == ScoutAccessOAuth.resource.appendingPathComponent("api/chat/threads")
            && response.statusCode == 401
            && ScoutAuthenticationQualification.HostedAdmission(rawValue:
                response.value(forHTTPHeaderField: "X-Scout-Access-Admission") ?? "") != nil
    }

    private static func verifiedDenial(_ data: Data, response: HTTPURLResponse, probe: URLRequest,
                                       profile: ScoutEndpointProfile) -> Bool {
        guard response.url == probe.url, response.value(forHTTPHeaderField: "Location") == nil else { return false }
        guard ScoutAirAccountConfiguration.applies(to: profile) else { return verifiedDenial(response) }
        // Only native_account emits this pair, after require_access has verified the signed Air assertion.
        return ScoutRequestAuthentication.isInvalidAccountResponse(response)
            && response.mimeType == "application/json" && data.count <= 1_024
            && (try? JSONDecoder().decode([String: String].self, from: data)) == ["detail": "Air account session required"]
    }

    private static func confirmedLogout(_ data: Data, _ response: URLResponse, at url: URL?) -> Bool {
        guard let http = response as? HTTPURLResponse, http.url == url, http.statusCode == 200,
              http.value(forHTTPHeaderField: "Location") == nil, http.mimeType == "application/json",
              data.count <= 1_024 else { return false }
        return (try? JSONDecoder().decode([String: Bool].self, from: data)) == ["ok": true]
    }

    private static func prepareLogout(_ request: inout URLRequest, _ profile: ScoutEndpointProfile,
                                      _ account: ScoutAccountSession) async throws {
        if ScoutAirAccountConfiguration.applies(to: profile) {
            try await ScoutRequestAuthentication.prepare(to: &request, endpoint: profile, apiKey: nil, accountSession: account)
        } else {
            try ScoutRequestAuthentication.apply(to: &request, endpoint: profile, apiKey: nil, accountSession: account)
        }
    }

    @MainActor
    static func logout(profile: ScoutEndpointProfile, store: ScoutAccountSessionStore, defaults: UserDefaults = .standard,
                       isCurrent: () -> Bool,
                       prepare: (inout URLRequest, ScoutEndpointProfile, ScoutAccountSession) async throws -> Void = prepareLogout,
                       send: (URLRequest) async throws -> (Data, URLResponse) = { try await URLSession.scoutAuthenticated.data(for: $0) }
    ) async throws -> Outcome? {
        let binding = ScoutConnectionIdentity(endpoint: profile)
        func selected() -> Bool {
            guard !Task.isCancelled, isCurrent(), let data = defaults.data(forKey: "scout.activeEndpointProfile"),
                  let active = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: data) else { return false }
            return ScoutConnectionIdentity(endpoint: active) == binding && active.transportType == profile.transportType
        }
        guard selected() else { return nil }
        guard let account = try store.load(for: profile) else { return .localOnly }
        let registered = profile.authenticationMode == .remoteSession && ScoutAccessOAuth.supportsAccountSignIn(profile)
        let prepared: URLRequest?
        do {
            let base: URL
            if registered {
                base = try ScoutAccessOAuth.registration(for: profile).resource
            } else {
                _ = try ScoutAccessOAuth.origin(for: profile)
                guard let url = URL(string: profile.baseURL.trimmingCharacters(in: .whitespacesAndNewlines)) else {
                    throw ScoutRequestAuthenticationError.wrongConnection
                }
                base = url
            }
            var request = URLRequest(url: base.appendingPathComponent("api/auth/logout"))
            request.httpMethod = "POST"
            request.httpShouldHandleCookies = false
            try await prepare(&request, profile, account)
            if registered {
                guard try preparedCredentials(in: request, resource: base).account == account.token else {
                    throw ScoutRequestAuthenticationError.wrongConnection
                }
            }
            prepared = request
        } catch {
            prepared = nil
        }

        // Remove the original selection even on preparation failure. A later account selection is independent.
        guard try store.delete(for: profile, ifMatching: account.token) else { return nil }
        let generation = defaults.integer(forKey: "scout.accountSessionGeneration")
        func current() -> Bool {
            selected() && defaults.integer(forKey: "scout.accountSessionGeneration") == generation
        }
        guard current() else { return nil }
        guard let logout = prepared else { return .localOnly }
        do {
            let (data, response) = try await send(logout)
            return await verifyLogout(logout, data: data, response: response, profile: profile, isCurrent: current, send: send)
        } catch {
            return current() ? .localOnly : nil
        }
    }

    @MainActor
    static func verifyLogout(_ logout: URLRequest, data: Data, response: URLResponse, profile: ScoutEndpointProfile,
                             isCurrent: () -> Bool,
                             send: (URLRequest) async throws -> (Data, URLResponse)) async -> Outcome? {
        guard isCurrent() else { return nil }
        guard confirmedLogout(data, response, at: logout.url) else { return .localOnly }
        guard profile.authenticationMode == .remoteSession, ScoutAccessOAuth.supportsAccountSignIn(profile) else {
            return .revocationConfirmed
        }
        do {
            let probe = try request(from: logout, profile: profile)
            let (data, response) = try await send(probe)
            guard isCurrent() else { return nil }
            guard let http = response as? HTTPURLResponse,
                  verifiedDenial(data, response: http, probe: probe, profile: profile) else { return .replayUnproven }
            return .replayDenied
        } catch {
            return isCurrent() ? .replayUnproven : nil
        }
    }
}

#if canImport(UIKit)
import UIKit
import AuthenticationServices
import SwiftUI

@MainActor
final class ScoutAccountSignIn: NSObject, ObservableObject, ASWebAuthenticationPresentationContextProviding {
    @Published private(set) var isWorking = false
    @Published private(set) var message: String?
    @Published private(set) var qualification: ScoutAuthenticationQualification?
    private var receiptPoll: Task<Void, Never>?
    private var browser: ASWebAuthenticationSession?
    private var operation: UUID?
    private let store = ScoutAccountSessionStore()
    // Process-local comparison only: never persisted or emitted in diagnostics.
    private var accountFingerprint: Data?

    private func fingerprint(_ account: ScoutAccountSession?) -> Data? {
        account.map { Data(SHA256.hash(data: Data($0.token.utf8))) }
    }

    func authorityDidChange(profile: ScoutEndpointProfile) {
        // Preserve the browser/controller while an operation is active. Every
        // operation also rechecks authority when it finishes, including changes
        // that arrived while it was awaiting a network response.
        guard !isWorking else { return }
        let current = try? store.load(for: profile)
        guard fingerprint(current) != accountFingerprint else { return }
        qualification = nil
        message = nil
        restoreStatus(profile: profile)
    }

    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor {
        UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }.flatMap(\.windows).first(where: \.isKeyWindow) ?? ASPresentationAnchor()
    }

    func cancel() {
        operation = nil; receiptPoll?.cancel(); receiptPoll = nil
        browser?.cancel(); browser = nil; isWorking = false; message = nil
        qualification = nil; accountFingerprint = nil
    }

    func restoreStatus(profile: ScoutEndpointProfile) {
        guard !isWorking, message == nil else { return }
        do {
            let stored = try store.load(for: profile)
            accountFingerprint = fingerprint(stored)
            guard let account = stored else {
                message = "No Guardian account session is stored for this connection."
                return
            }
            try account.validate(for: profile)
            message = "Guardian account session restored from this connection's Keychain. Check account session to qualify current authorization."
        } catch {
            message = (error as? ScoutRequestAuthenticationError)?.errorDescription ?? "Could not read the account session from Keychain."
        }
    }

    private func authorize(_ url: URL, freshAirSession: Bool = false, didLaunch: () -> Void) async throws -> URL {
        try await withCheckedThrowingContinuation { continuation in
            let session = ASWebAuthenticationSession(url: url, callbackURLScheme: ScoutAccessOAuth.callback.scheme) { callback, error in
                if let callback, error == nil { continuation.resume(returning: callback) }
                else { continuation.resume(throwing: ScoutAccessOAuthError.rejectedAuthorization) }
            }
            session.presentationContextProvider = self
            session.prefersEphemeralWebBrowserSession = freshAirSession
            browser = session
            if session.start() { didLaunch() }
            else { browser = nil; continuation.resume(throwing: ScoutAccessOAuthError.rejectedAuthorization) }
        }
    }

    private func observe(_ stage: ScoutAuthenticationQualification.Stage, _ status: ScoutAuthenticationQualification.Status,
                         _ classification: ScoutAuthenticationQualification.Classification, http: Int? = nil) {
        qualification?.record(stage, status, classification, httpStatus: http)
    }

    private func readReceipt(ingress: ScoutAccessOAuth.Credential, identity: UUID) async {
        guard let evidence = qualification else { return }
        do {
            let (data, response) = try await URLSession.scoutAuthenticated.data(for: evidence.receiptRequest(ingress: ingress))
            guard operation == identity, !Task.isCancelled,
                  (response as? HTTPURLResponse)?.statusCode == 200 else {
                if operation == identity, !Task.isCancelled { qualification?.correlationLost() }
                return
            }
            let receipt = try JSONDecoder().decode(ScoutAuthenticationQualification.BackendReceipt.self, from: data)
            qualification?.merge(receipt)
        } catch {
            if operation == identity, !Task.isCancelled { qualification?.correlationLost() }
            // Missing runtime evidence is unobserved, never authentication failure.
        }
    }

    func signIn(profile: ScoutEndpointProfile) async {
        guard !isWorking else { return }
        if ScoutAirAccountConfiguration.applies(to: profile) {
            await signInAir(profile: profile)
            return
        }
        let identity = UUID(); operation = identity; isWorking = true
        var stage = ScoutAuthenticationQualification.Stage.ingress
        defer {
            if operation == identity {
                receiptPoll?.cancel(); receiptPoll = nil; isWorking = false; browser = nil
                authorityDidChange(profile: profile)
            }
        }
        do {
            try ScoutAccessOAuth.requireHosted(profile)
            qualification = try ScoutAuthenticationQualification(profile: profile)
            let storedIngress: ScoutAccessOAuth.Credential?
            if try ScoutAccessCredentialStore().load(for: profile) != nil {
                storedIngress = try await ScoutIngressRenewal.shared.credential(for: profile)
            } else {
                storedIngress = nil
            }
            guard operation == identity else { return }
            let availability = ScoutAuthenticationQualification.ingressAvailability(expiresAt: storedIngress?.expiresAt)
            observe(.ingress, availability.status, availability.classification)
            guard let ingress = storedIngress, availability.status == .passed else {
                message = availability.classification == .credentialExpired
                    ? "Stored ingress authorization has expired. Check stored ingress to renew the existing grant before Guardian sign-in."
                    : "No ingress credential is stored for this connection. Authorize hosted ingress before Guardian sign-in."
                return
            }
            stage = .browser
            // Register only a public UUID before asking the operator to sign in.
            let (receiptData, receiptResponse) = try await URLSession.scoutAuthenticated.data(for: qualification!.receiptRequest(ingress: ingress, begin: true))
            guard operation == identity else { return }
            guard (receiptResponse as? HTTPURLResponse)?.statusCode == 200 else {
                let http = receiptResponse as? HTTPURLResponse
                let classification = ScoutAuthenticationQualification.correlationFailure(data: receiptData, httpStatus: http?.statusCode,
                    rejection: http?.value(forHTTPHeaderField: "X-Scout-Qualification-Rejection"))
                observe(.browser, .failed, classification, http: http?.statusCode)
                message = "Runtime correlation is unavailable. Guardian browser login was not launched."
                return
            }
            let initialReceipt = try JSONDecoder().decode(ScoutAuthenticationQualification.BackendReceipt.self, from: receiptData)
            guard initialReceipt.attempt_id == qualification?.publicID else { throw ScoutAccessOAuthError.invalidResponse }
            guard let admitted = receiptResponse as? HTTPURLResponse,
                  qualification?.qualifyHostedAdmission(admitted) == true else { throw ScoutAccessOAuthError.invalidResponse }
            qualification?.merge(initialReceipt)
            var attempt = try ScoutAccountHandoffAttempt(qualificationID: qualification!.attemptID)
            stage = .browser
            message = "Sign in with your existing Guardian account, then choose Continue to Scout."
            receiptPoll = Task { [weak self] in
                for _ in 0..<300 {
                    guard !Task.isCancelled, let self, self.operation == identity else { return }
                    await self.readReceipt(ingress: ingress, identity: identity)
                    try? await Task.sleep(nanoseconds: 2_000_000_000)
                }
            }
            let callback = try await authorize(attempt.browserURL) { self.observe(.browser, .passed, .confirmed) }
            guard operation == identity else { return }
            observe(.callback, .passed, .confirmed)
            await readReceipt(ingress: ingress, identity: identity)
            guard operation == identity else { return }
            stage = .state
            let currentIngress = try await ScoutIngressRenewal.shared.credential(for: profile)
            guard operation == identity else { return }
            let request = try attempt.exchangeRequest(callback: callback, ingress: currentIngress)
            observe(.state, .passed, .confirmed)
            stage = .exchange
            let (data, response) = try await URLSession.scoutAuthenticated.data(for: request)
            guard operation == identity else { return }
            guard let http = response as? HTTPURLResponse else { throw ScoutAccessOAuthError.invalidResponse }
            guard http.statusCode == 200 else {
                observe(.exchange, .failed, .rejected, http: http.statusCode)
                message = "Guardian handoff exchange failed. See authentication qualification."
                return
            }
            observe(.accountLogin, .passed, .confirmed, http: 200)
            observe(.exchange, .passed, .confirmed, http: 200)
            stage = .nativeSession
            guard http.value(forHTTPHeaderField: "X-Scout-Native-Session-Issued") == "true" else {
                observe(.nativeSession, .failed, .invalidReply)
                message = "Fresh native session issuance was not confirmed."
                return
            }
            let account = try ScoutAccountHandoffAttempt.decode(data, profile: profile)
            observe(.nativeSession, .passed, .confirmed)
            stage = .keychain
            accountFingerprint = fingerprint(account)
            try store.save(account, for: profile)
            guard let persisted = try store.load(for: profile) else { throw ScoutRequestAuthenticationError.sessionRequired }
            try persisted.validate(for: profile)
            guard persisted.token == account.token, persisted.userID == account.userID,
                  persisted.expiresAt == account.expiresAt else { throw ScoutRequestAuthenticationError.invalidSession }
            observe(.keychain, .passed, .confirmed)
            stage = .protectedRead
            await qualifyProtectedRead(profile: profile, identity: identity)
        } catch {
            guard operation == identity else { return }
            let classification: ScoutAuthenticationQualification.Classification
            if stage == .state, error as? ScoutRequestAuthenticationError == .ingressRequired {
                observe(stage, .failed, .credentialExpired)
                message = "Ingress authorization expired while the Guardian browser was open. Check stored ingress to renew the existing grant, then sign in again. No handoff exchange was sent."
                return
            }
            if stage == .state { classification = .invalidCallback }
            else if stage == .ingress || stage == .keychain { classification = .storageFailure }
            else if error is DecodingError { classification = .invalidReply }
            else if error as? ScoutAccessOAuthError == .rejectedAuthorization { classification = .cancelled }
            else { classification = .transportFailure }
            observe(stage, .failed, classification)
            message = "Guardian sign-in did not finish. See authentication qualification for the first unqualified stage."
        }
    }

    private func signInAir(profile: ScoutEndpointProfile) async {
        let identity = UUID()
        operation = identity
        qualification = nil
        isWorking = true
        message = "Checking this Air connection."
        defer { if operation == identity { isWorking = false; browser = nil } }
        let generation = UserDefaults.standard.integer(forKey: "scout.accountSessionGeneration")
        func checkCurrent() throws {
            guard operation == identity,
                  UserDefaults.standard.integer(forKey: "scout.accountSessionGeneration") == generation else {
                throw ScoutAccessOAuthError.superseded
            }
        }
        do {
            let ingress = try await ScoutIngressRenewal.shared.credential(for: profile)
            try checkCurrent()
            let configuration = try ScoutAirAccountConfiguration.configurationRequest(profile: profile, ingress: ingress)
            let (configData, configResponse) = try await URLSession.scoutAuthenticated.data(for: configuration)
            try checkCurrent()
            try ScoutAirAccountConfiguration.validateConfiguration(configData, response: configResponse)

            var attempt = try ScoutAccountHandoffAttempt(resource: ScoutServerPreset.air.url)
            message = "Sign in to your Air account, then choose Continue to Scout."
            let destination = attempt.browserURL
            let keys = URLComponents(url: destination, resolvingAgainstBaseURL: false)?.queryItems?.map(\.name) ?? []
            if destination.path == "/login" { AirDiagnostic.shared.mark(.handoffLogin) }
            if keys.contains("scout_state") { AirDiagnostic.shared.mark(.statePresent) }
            if keys.contains("scout_challenge") { AirDiagnostic.shared.mark(.challengePresent) }
            let callback = try await authorize(destination, freshAirSession: true) {
                AirDiagnostic.shared.mark(.guardianBrowser)
            }
            AirDiagnostic.shared.mark(.guardianCallback)
            try checkCurrent()
            let renewed = try await ScoutIngressRenewal.shared.credential(for: profile)
            try checkCurrent()
            let request = try attempt.exchangeRequest(callback: callback, ingress: renewed)
            let (data, response) = try await URLSession.scoutAuthenticated.data(for: request)
            try checkCurrent()
            guard let http = response as? HTTPURLResponse, http.statusCode == 200,
                  http.url == request.url,
                  http.value(forHTTPHeaderField: "X-Scout-Native-Session-Issued") == "true" else {
                throw ScoutAccessOAuthError.invalidResponse
            }
            let account = try ScoutAccountHandoffAttempt.decode(data, profile: profile)
            var probe = URLRequest(url: ScoutServerPreset.air.url.appendingPathComponent("api/chat/threads"))
            probe.timeoutInterval = 10
            try ScoutRequestAuthentication.apply(to: &probe, endpoint: profile, apiKey: nil,
                                                 accountSession: account, ingress: renewed)
            try checkCurrent()
            let (threads, protected) = try await URLSession.scoutAuthenticated.data(for: probe)
            try checkCurrent()
            guard let read = protected as? HTTPURLResponse, read.url == probe.url, read.statusCode == 200,
                  try JSONDecoder().decode(ScoutChatThreadsResponse.self, from: threads).threads != nil else {
                throw ScoutAccessOAuthError.invalidResponse
            }
            try store.save(account, for: profile)
            accountFingerprint = fingerprint(account)
            AirDiagnostic.shared.mark(.signedIn)
            message = "Signed in to Air. Protected thread read succeeded."
        } catch {
            guard operation == identity else { return }
            AirDiagnostic.shared.mark(.guardianStopped)
            message = "Air account sign-in did not finish. Check this connection and try again."
        }
    }

    private func qualifyProtectedRead(profile: ScoutEndpointProfile, identity: UUID) async {
        do {
            _ = try await ScoutIngressRenewal.shared.credential(for: profile)
            guard operation == identity else { return }
            let request = try ScoutAuthenticationQualification.protectedRequest(profile: profile, identity: qualification?.attemptID ?? UUID())
            let (data, response) = try await URLSession.scoutAuthenticated.data(for: request)
            guard operation == identity else { return }
            guard let http = response as? HTTPURLResponse else { throw ScoutAccessOAuthError.invalidResponse }
            if ScoutRequestAuthentication.isInvalidAccountResponse(http) {
                try? ScoutRequestAuthentication.validate(response: http, endpoint: profile, request: request)
                observe(.protectedRead, .failed, .invalidSession, http: http.statusCode)
                message = "Guardian rejected the native account session. Sign in again."
                return
            }
            guard http.statusCode == 200 else {
                observe(.protectedRead, .failed, .rejected, http: http.statusCode)
                message = "Native account session stored; protected Guardian read failed."
                return
            }
            let threads = try JSONDecoder().decode(ScoutChatThreadsResponse.self, from: data)
            guard threads.threads != nil else { throw ScoutAccessOAuthError.invalidResponse }
            observe(.protectedRead, .passed, .confirmed, http: 200)
            message = qualification?.firstUnqualifiedStage == nil
                ? "All nine authentication stages qualified. Protected Guardian thread read succeeded."
                : "Stored account protected read succeeded; this sign-in attempt still has unqualified stages."
        } catch {
            guard operation == identity else { return }
            let classification: ScoutAuthenticationQualification.Classification = error is DecodingError ? .invalidReply
                : (error is ScoutRequestAuthenticationError ? .invalidSession : .transportFailure)
            observe(.protectedRead, .failed, classification)
            message = "Native protected read is unqualified. See authentication qualification."
        }
    }

    func check(profile: ScoutEndpointProfile) async {
        guard !isWorking else { return }
        authorityDidChange(profile: profile)
        let identity = UUID(); operation = identity; isWorking = true
        defer { if operation == identity { isWorking = false; authorityDidChange(profile: profile) } }
        if qualification?.result(for: .keychain).status == .passed {
            await qualifyProtectedRead(profile: profile, identity: identity)
            return
        }
        let result = await ScoutGuardianThreadsProbe.probe(endpoint: profile)
        guard operation == identity else { return }
        if result.httpStatus == 200, result.threads != nil {
            message = "Guardian account-session protected read qualified. " + result.message
        } else { message = "Account-session protected read remains unqualified. " + result.message }
    }

    func logout(profile: ScoutEndpointProfile) async {
        guard !isWorking else { return }
        let identity = UUID()
        operation = identity
        isWorking = true
        qualification = nil
        message = nil
        defer { if operation == identity { isWorking = false } }
        do {
            let result = try await ScoutHostedLogoutProof.logout(profile: profile, store: store, isCurrent: { self.operation == identity })
            guard operation == identity, let result else { return }
            accountFingerprint = nil
            message = result.message
        } catch {
            guard operation == identity else { return }
            message = "Guardian logout did not finish. Check this connection's local account status."
        }
    }
}
#endif
