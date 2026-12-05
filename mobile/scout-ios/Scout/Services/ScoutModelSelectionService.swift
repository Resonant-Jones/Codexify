import Foundation

struct ScoutModelSelectionScope: Hashable {
    enum Target: Hashable { case draft(UUID), thread(Int) }

    let connection: ScoutConnectionIdentity
    let accountGeneration: Int
    let target: Target

    var threadID: Int? {
        if case .thread(let id) = target { return id }
        return nil
    }

    var isDraft: Bool { threadID == nil }
    var isPersonal: Bool { connection.authenticationMode == ScoutEndpointAuthenticationMode.localAPIKey.rawValue }

    init?(composerScope: ScoutComposerFlow.Scope?) {
        guard let composerScope else { return nil }
        if let threadID = composerScope.threadID, threadID > 0, composerScope.draftID == nil {
            target = .thread(threadID)
        } else if let draftID = composerScope.draftID, composerScope.threadID == nil {
            target = .draft(draftID)
        } else {
            return nil
        }
        connection = composerScope.connection
        accountGeneration = composerScope.accountGeneration
    }
}

struct ScoutThreadModelSnapshot: Equatable {
    let binding: ScoutModelBinding?
    let projectName: String?
    var inferenceMode: String? = nil
}

enum ScoutModelSelectionError: Error, Equatable {
    case authenticationRequired, denied, unavailable, changedContext, rejected, uncertain, readbackRequired
}

@MainActor
struct ScoutModelSelectionService {
    var session: URLSession = .scoutAuthenticated
    var selectedContext: () throws -> ScoutThreadActionContext = ScoutThreadActionContext.selected
    var loadAccountSession: (ScoutEndpointProfile) throws -> ScoutAccountSession? = {
        try ScoutAccountSessionStore().load(for: $0)
    }
    var accountGeneration: () -> Int = {
        UserDefaults.standard.integer(forKey: "scout.accountSessionGeneration")
    }

    func choices(scope: ScoutModelSelectionScope, expectedAccount: String? = nil,
                 isCurrent: () -> Bool) async throws -> ScoutModelChoicesSnapshot {
        let account = try capture(scope, expectedAccount: expectedAccount, isCurrent: isCurrent)
        if scope.isPersonal {
            let data = try await request("api/llm/catalog", account: account, isCurrent: isCurrent)
            guard let catalog = try? JSONDecoder().decode(ScoutLLMCatalogSnapshot.self, from: data),
                  catalog.providers != nil else { throw ScoutModelSelectionError.unavailable }
            return .init(personal: catalog)
        }
        let data = try await request("api/chat/model-choices", account: account, isCurrent: isCurrent)
        guard let snapshot = try? JSONDecoder().decode(ScoutModelChoicesSnapshot.self, from: data) else {
            throw ScoutModelSelectionError.unavailable
        }
        return snapshot
    }

    func readThread(scope: ScoutModelSelectionScope, isCurrent: () -> Bool) async throws -> ScoutThreadModelSnapshot {
        guard let threadID = scope.threadID else { throw ScoutModelSelectionError.rejected }
        let account = try capture(scope, isCurrent: isCurrent)
        return try await readThread(threadID, account: account, isCurrent: isCurrent)
    }

    func save(_ choice: ScoutModelChoice, scope: ScoutModelSelectionScope,
              expectedAccount: String? = nil, inferenceMode: String? = nil,
              isCurrent: () -> Bool) async throws -> ScoutThreadModelSnapshot {
        guard let threadID = scope.threadID, scope.isPersonal || choice.binding.providerId == "local",
              inferenceMode == nil || scope.isPersonal else {
            throw ScoutModelSelectionError.rejected
        }
        let account = try capture(scope, expectedAccount: expectedAccount, isCurrent: isCurrent)
        let path = "api/chat/threads/\(threadID)/config"
        let data = try await request(path, binding: choice.binding, inferenceMode: inferenceMode, account: account,
                                     isCurrent: isCurrent)
        guard let receipt = try? JSONDecoder().decode(WriteReceipt.self, from: data),
              receipt.ok, receipt.thread_id == threadID,
              receipt.thread_config.binding == choice.binding,
              inferenceMode == nil || receipt.thread_config.inferenceMode == inferenceMode else {
            throw ScoutModelSelectionError.uncertain
        }
        // The exact receipt confirmed the write. Its current saved value
        // still needs an authoritative read.
        guard let persisted = try? await readThread(threadID, account: account, isCurrent: isCurrent),
              persisted.binding == choice.binding,
              inferenceMode == nil || persisted.inferenceMode == inferenceMode else {
            throw ScoutModelSelectionError.readbackRequired
        }
        return persisted
    }

    private struct AccountRequest {
        let scope: ScoutModelSelectionScope
        let context: ScoutThreadActionContext
        let credential: ScoutAccountSession?
    }

    private func capture(_ scope: ScoutModelSelectionScope, expectedAccount: String? = nil,
                         isCurrent: () -> Bool) throws -> AccountRequest {
        guard isCurrent(), accountGeneration() == scope.accountGeneration, !Task.isCancelled else {
            throw ScoutModelSelectionError.changedContext
        }
        guard let context = try? selectedContext() else {
            throw ScoutModelSelectionError.authenticationRequired
        }
        guard scope.connection == ScoutConnectionIdentity(endpoint: context.endpoint),
              expectedAccount == nil || context.scope == expectedAccount else {
            throw ScoutModelSelectionError.changedContext
        }
        if scope.isPersonal {
            // The hosted Preview inventory remains account-only, even if a
            // custom profile points its operator credential at that hostname.
            guard (try? ScoutAccessOAuth.origin(for: context.endpoint))?.lowercased()
                != ScoutAccessOAuth.resource.absoluteString.lowercased() else {
                throw ScoutModelSelectionError.authenticationRequired
            }
            return .init(scope: scope, context: context, credential: nil)
        }
        guard context.endpoint.authenticationMode == .remoteSession,
              let credential = try? loadAccountSession(context.endpoint),
              let captured = try? ScoutThreadActionContext(endpoint: context.endpoint, accountSession: credential),
              captured.isCurrent(context) else {
            throw ScoutModelSelectionError.authenticationRequired
        }
        return .init(scope: scope, context: captured, credential: credential)
    }

    private func requireCurrent(_ account: AccountRequest, isCurrent: () -> Bool,
                                writeDispatched: Bool = false) throws {
        guard !Task.isCancelled, isCurrent(), accountGeneration() == account.scope.accountGeneration,
              let selected = try? selectedContext(), account.context.isCurrent(selected) else {
            throw writeDispatched ? ScoutModelSelectionError.uncertain : .changedContext
        }
    }

    private func request(_ path: String, binding: ScoutModelBinding? = nil, inferenceMode: String? = nil,
                         account: AccountRequest, isCurrent: () -> Bool) async throws -> Data {
        try requireCurrent(account, isCurrent: isCurrent)
        let endpoint = account.context.endpoint
        let base = endpoint.baseURL.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let url = URL(string: base)?.appendingPathComponent(path) else {
            throw ScoutModelSelectionError.unavailable
        }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 10)
        request.httpMethod = binding == nil ? "GET" : "PATCH"
        if let binding {
            var fields = ["providerId": binding.providerId, "modelId": binding.modelId]
            fields["inferenceMode"] = inferenceMode
            request.httpBody = try JSONEncoder().encode(fields)
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        do {
            if endpoint.authenticationMode == .localAPIKey {
                try await account.context.preparePersonalRequest(&request)
            } else {
                try await ScoutRequestAuthentication.prepare(to: &request, endpoint: endpoint, apiKey: nil,
                                                             accountSession: account.credential)
            }
        } catch {
            try requireCurrent(account, isCurrent: isCurrent)
            throw ScoutModelSelectionError.authenticationRequired
        }
        try requireCurrent(account, isCurrent: isCurrent)
        let (data, response): (Data, URLResponse)
        do {
            (data, response) = try await session.data(for: request)
        } catch {
            try requireCurrent(account, isCurrent: isCurrent, writeDispatched: binding != nil)
            throw binding == nil ? ScoutModelSelectionError.unavailable : .uncertain
        }
        try requireCurrent(account, isCurrent: isCurrent, writeDispatched: binding != nil)
        guard let http = response as? HTTPURLResponse else {
            throw binding == nil ? ScoutModelSelectionError.unavailable : .uncertain
        }
        // Use the shared compare-and-delete behavior for canonical session rejection.
        do { try ScoutRequestAuthentication.validate(response: http, endpoint: endpoint, request: request) }
        catch { throw ScoutModelSelectionError.authenticationRequired }
        switch http.statusCode {
        case 200: return data
        case 401: throw ScoutModelSelectionError.authenticationRequired
        case 403: throw ScoutModelSelectionError.denied
        case 400, 404, 422: throw binding == nil ? ScoutModelSelectionError.unavailable : .rejected
        default: throw binding == nil ? ScoutModelSelectionError.unavailable : .uncertain
        }
    }

    private func readThread(_ id: Int, account: AccountRequest,
                            isCurrent: () -> Bool) async throws -> ScoutThreadModelSnapshot {
        let data = try await request("api/chat/threads/\(id)", account: account, isCurrent: isCurrent)
        guard let receipt = try? JSONDecoder().decode(ThreadReceipt.self, from: data),
              receipt.ok, receipt.thread.id == id else {
            throw ScoutModelSelectionError.unavailable
        }
        return .init(binding: receipt.thread.thread_config?.binding, projectName: receipt.thread.project_name,
                     inferenceMode: receipt.thread.thread_config?.inferenceMode)
    }

    private struct Configuration: Decodable {
        let providerId: String?
        let modelId: String?
        let inferenceMode: String?

        var binding: ScoutModelBinding? {
            guard let providerId, let modelId,
                  !providerId.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
                  !modelId.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return nil }
            return .init(providerId: providerId, modelId: modelId)
        }
    }

    private struct ThreadReceipt: Decodable {
        struct Thread: Decodable {
            let id: Int
            let project_name: String?
            let thread_config: Configuration?
        }
        let ok: Bool
        let thread: Thread
    }

    private struct WriteReceipt: Decodable {
        let ok: Bool
        let thread_id: Int
        let thread_config: Configuration
    }
}
