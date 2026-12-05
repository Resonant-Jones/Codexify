import Foundation

enum ScoutRequestAuthenticationError: LocalizedError, Equatable {
    case unsupportedRemoteSession, airReadOnly
    case sessionRequired, expiredSession, invalidSession, wrongConnection, ingressRequired

    var errorDescription: String? {
        switch self {
        case .unsupportedRemoteSession:
            return "Remote-session authentication is not implemented in Scout yet. No request was sent."
        case .airReadOnly: return "This Air account supports reading Projects, threads, and messages."
        case .sessionRequired: return "Sign in to Guardian for this connection. No account session is stored; no request was sent."
        case .expiredSession: return "Guardian account session has expired. Sign in again; no request was sent."
        case .invalidSession: return "Guardian account session is invalid. Sign in again."
        case .wrongConnection: return "This credential does not belong to this connection. No request was sent."
        case .ingressRequired: return "Sign in to Cloudflare Access for this connection before sending a request."
        }
    }
}

struct ScoutRequestAuthentication {
    private static func validateTarget(_ request: URLRequest, endpoint: ScoutEndpointProfile) throws -> String {
        let origin = try ScoutAccessOAuth.origin(for: endpoint)
        guard let url = request.url, url.scheme?.lowercased() == "https", url.user == nil, url.password == nil,
              let host = url.host,
              "https://" + host.lowercased() + ((url.port == nil || url.port == 443) ? "" : ":\(url.port!)") == origin else {
            throw ScoutRequestAuthenticationError.wrongConnection
        }
        return origin
    }

    static func prepare(to request: inout URLRequest, endpoint: ScoutEndpointProfile, apiKey: String?,
                        accountSession: ScoutAccountSession? = nil) async throws {
        request.setValue(nil, forHTTPHeaderField: "Authorization")
        request.setValue(nil, forHTTPHeaderField: "X-API-Key")
        request.setValue(nil, forHTTPHeaderField: "X-Guardian-Account-Session")
        let origin = try validateTarget(request, endpoint: endpoint)
        if origin == ScoutServerPreset.air.url.absoluteString && endpoint.authenticationMode == .localAPIKey {
            let generation = UserDefaults.standard.integer(forKey: "scout.accountSessionGeneration")
            let ingress = try await ScoutIngressRenewal.shared.credential(for: endpoint)
            try Task.checkCancellation()
            guard UserDefaults.standard.integer(forKey: "scout.accountSessionGeneration") == generation else {
                throw ScoutRequestAuthenticationError.ingressRequired
            }
            try apply(to: &request, endpoint: endpoint, apiKey: apiKey, ingress: ingress)
            return
        }
        let air = ScoutAirAccountConfiguration.isAir(endpoint)
        if air { try requireAirReadScope(request, endpoint: endpoint) }
        guard endpoint.authenticationMode == .remoteSession,
              air || origin == ScoutAccessOAuth.resource.absoluteString else {
            try apply(to: &request, endpoint: endpoint, apiKey: apiKey, accountSession: accountSession)
            return
        }
        let stored = try (air || accountSession == nil) ? ScoutAccountSessionStore().load(for: endpoint) : nil
        guard let account = accountSession ?? stored else {
            throw ScoutRequestAuthenticationError.sessionRequired
        }
        if air && stored?.token != account.token {
            throw ScoutRequestAuthenticationError.wrongConnection
        }
        try account.validate(for: endpoint)
        let generation = UserDefaults.standard.integer(forKey: "scout.accountSessionGeneration")
        let ingress = try await ScoutIngressRenewal.shared.credential(for: endpoint)
        try Task.checkCancellation()
        guard UserDefaults.standard.integer(forKey: "scout.accountSessionGeneration") == generation else {
            throw ScoutRequestAuthenticationError.sessionRequired
        }
        // Reload stored account after the await so logout cannot restore authority.
        if air || accountSession == nil {
            guard let current = try ScoutAccountSessionStore().load(for: endpoint), current.token == account.token else {
                throw ScoutRequestAuthenticationError.sessionRequired
            }
        }
        try apply(to: &request, endpoint: endpoint, apiKey: apiKey, accountSession: account, ingress: ingress)
    }
    static func isInvalidAccountResponse(_ response: HTTPURLResponse) -> Bool {
        response.statusCode == 401 && response.value(forHTTPHeaderField: "X-Guardian-Auth-Failure") == "ACCOUNT_SESSION_INVALID"
    }

    static func validate(response: HTTPURLResponse, endpoint: ScoutEndpointProfile, request: URLRequest) throws {
        guard endpoint.authenticationMode == .remoteSession, isInvalidAccountResponse(response) else { return }
        let hosted = try ScoutAccessOAuth.origin(for: endpoint) == ScoutAccessOAuth.resource.absoluteString
            || ScoutAirAccountConfiguration.applies(to: endpoint)
        guard let rejected = selectedAccountToken(in: request, hosted: hosted) else { return }
        try ScoutAccountSessionStore().delete(for: endpoint, ifMatching: rejected)
        throw ScoutRequestAuthenticationError.invalidSession
    }

    static func selectedAccountToken(in request: URLRequest, hosted: Bool) -> String? {
        if hosted { return request.value(forHTTPHeaderField: "X-Guardian-Account-Session") }
        guard let bearer = request.value(forHTTPHeaderField: "Authorization"), bearer.hasPrefix("Bearer ") else { return nil }
        let token = String(bearer.dropFirst(7))
        return token.isEmpty ? nil : token
    }

    static func allowsAirAccountRequest(method: String, path: String) -> Bool {
        if method == "POST" { return path == "/api/auth/logout" }
        return method == "GET" && (
            path == "/api/auth/scout/profile" || path == "/api/projects" || path == "/api/chat/threads"
                || path.range(of: #"^/api/chat/[1-9][0-9]*/messages$"#, options: .regularExpression) != nil
        )
    }

    private static func requireAirReadScope(_ request: URLRequest, endpoint: ScoutEndpointProfile) throws {
        guard ScoutAirAccountConfiguration.applies(to: endpoint) else {
            throw ScoutRequestAuthenticationError.unsupportedRemoteSession
        }
        guard let url = request.url,
              allowsAirAccountRequest(method: request.httpMethod ?? "GET", path: url.path(percentEncoded: true)) else {
            throw ScoutRequestAuthenticationError.airReadOnly
        }
    }

    static func apply(
        to request: inout URLRequest,
        endpoint: ScoutEndpointProfile,
        apiKey: String?,
        accountSession: ScoutAccountSession? = nil,
        ingress: ScoutAccessOAuth.Credential? = nil,
        now: Date = Date()
    ) throws {
        request.setValue(nil, forHTTPHeaderField: "Authorization")
        request.setValue(nil, forHTTPHeaderField: "X-API-Key")
        request.setValue(nil, forHTTPHeaderField: "X-Guardian-Account-Session")

        let origin = try validateTarget(request, endpoint: endpoint)
        guard let url = request.url else { throw ScoutRequestAuthenticationError.wrongConnection }

        if origin == ScoutServerPreset.air.url.absoluteString && endpoint.authenticationMode == .localAPIKey {
            _ = try ScoutAccessOAuth.registration(for: endpoint)
            guard let ingress, ingress.expiresAt > now else {
                throw ScoutRequestAuthenticationError.ingressRequired
            }
            request.setValue("Bearer \(ingress.accessToken)", forHTTPHeaderField: "Authorization")
            return
        }

        if ScoutAirAccountConfiguration.isAir(endpoint) {
            try requireAirReadScope(request, endpoint: endpoint)
            guard let account = try accountSession ?? ScoutAccountSessionStore().load(for: endpoint) else {
                throw ScoutRequestAuthenticationError.sessionRequired
            }
            try account.validate(for: endpoint, now: now)
            guard let admission = try ingress ?? ScoutAccessCredentialStore().load(for: endpoint),
                  admission.expiresAt > now else { throw ScoutRequestAuthenticationError.ingressRequired }
            request.setValue("Bearer \(admission.accessToken)", forHTTPHeaderField: "Authorization")
            request.setValue(account.token, forHTTPHeaderField: "X-Guardian-Account-Session")
            return
        }

        switch endpoint.authenticationMode {
        case .localAPIKey:
            if let key = apiKey, !key.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                request.setValue(key, forHTTPHeaderField: "X-API-Key")
            }
        case .remoteSession:
            guard let session = try accountSession ?? ScoutAccountSessionStore().load(for: endpoint) else {
                throw ScoutRequestAuthenticationError.sessionRequired
            }
            try session.validate(for: endpoint, now: now)
            if origin == ScoutAccessOAuth.resource.absoluteString {
                try ScoutAccessOAuth.requireHosted(endpoint)
                guard let admission = try ingress ?? ScoutAccessCredentialStore().load(for: endpoint), admission.expiresAt > now else {
                    throw ScoutRequestAuthenticationError.ingressRequired
                }
                request.setValue("Bearer \(admission.accessToken)", forHTTPHeaderField: "Authorization")
                if url.path != "/health" {
                    request.setValue(session.token, forHTTPHeaderField: "X-Guardian-Account-Session")
                }
            } else {
                request.setValue("Bearer \(session.token)", forHTTPHeaderField: "Authorization")
            }
        }
    }
}
