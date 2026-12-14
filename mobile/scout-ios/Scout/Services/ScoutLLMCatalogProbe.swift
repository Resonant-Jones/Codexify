import Foundation

struct ScoutLLMCatalogResult {
    let httpStatus: Int?
    let latencyMilliseconds: Int?
    let snapshot: ScoutLLMCatalogSnapshot?
    let message: String
}

struct ScoutLLMCatalogProbe {

    @MainActor static func probe(
        endpoint: ScoutEndpointProfile,
        apiKey: String? = nil,
        accountSession: ScoutAccountSession? = nil,
        beforeDispatch: () throws -> Void = {},
        session: URLSession = .scoutAuthenticated
    ) async -> ScoutLLMCatalogResult {
        var urlString = endpoint.baseURL.trimmingCharacters(in: .whitespacesAndNewlines)

        guard !urlString.isEmpty else {
            return ScoutLLMCatalogResult(
                httpStatus: nil,
                latencyMilliseconds: nil,
                snapshot: nil,
                message: "Base URL is empty."
            )
        }

        if urlString.hasSuffix("/") {
            urlString = String(urlString.dropLast())
        }
        urlString += "/api/llm/catalog"

        guard let url = URL(string: urlString),
              let scheme = url.scheme, !scheme.isEmpty,
              url.host != nil else {
            return ScoutLLMCatalogResult(
                httpStatus: nil,
                latencyMilliseconds: nil,
                snapshot: nil,
                message: "Malformed catalog URL."
            )
        }

        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData)
        request.httpMethod = "GET"
        request.timeoutInterval = 5

        let requestStart = Date()

        do {
            try await ScoutRequestAuthentication.prepare(to: &request, endpoint: endpoint, apiKey: apiKey, accountSession: accountSession)
            try Task.checkCancellation()
            try beforeDispatch()
            let (data, response) = try await session.data(for: request)
            if let http = response as? HTTPURLResponse {
                try ScoutRequestAuthentication.validate(response: http, endpoint: endpoint, request: request)
            }
            let latencyMs = Int(requestStart.distance(to: Date()) * 1000)

            guard let httpResponse = response as? HTTPURLResponse else {
                return ScoutLLMCatalogResult(
                    httpStatus: nil,
                    latencyMilliseconds: latencyMs,
                    snapshot: nil,
                    message: "Unexpected response type from server."
                )
            }

            let statusCode = httpResponse.statusCode
            let snapshot = try? JSONDecoder().decode(ScoutLLMCatalogSnapshot.self, from: data)

            if (200..<300).contains(statusCode) {
                guard snapshot?.providers != nil else {
                    return .init(httpStatus: statusCode, latencyMilliseconds: latencyMs,
                                 snapshot: nil, message: "Guardian returned an unreadable model catalog.")
                }
                return ScoutLLMCatalogResult(
                    httpStatus: statusCode,
                    latencyMilliseconds: latencyMs,
                    snapshot: snapshot,
                    message: "Catalog retrieved (HTTP \(statusCode))."
                )
            } else {
                return ScoutLLMCatalogResult(
                    httpStatus: statusCode,
                    latencyMilliseconds: latencyMs,
                    snapshot: nil,
                    message: "Catalog request returned HTTP \(statusCode)."
                )
            }
        } catch let error as URLError where error.code == .timedOut {
            return ScoutLLMCatalogResult(
                httpStatus: nil,
                latencyMilliseconds: nil,
                snapshot: nil,
                message: "Catalog probe timed out after 5 seconds."
            )
        } catch {
            return ScoutLLMCatalogResult(
                httpStatus: nil,
                latencyMilliseconds: nil,
                snapshot: nil,
                message: "Catalog probe failed: \(error.localizedDescription)"
            )
        }
    }
}

/// Guardian resolves a nonempty thread_config before the completion body.
/// Read that same object and only patch a saved pair after explicit confirmation.
@MainActor
struct ScoutModelRequests {
    let endpoint: ScoutEndpointProfile
    let apiKey: String?
    var accountSession: ScoutAccountSession?
    var session: URLSession = .scoutAuthenticated

    enum Failure: LocalizedError {
        case catalog(String), unavailable, changed, unreadable, unconfirmed, rejected(Int)

        var errorDescription: String? {
            switch self {
            case .catalog(let message): return message
            case .unavailable: return "This model is unavailable. Choose another model or use Guardian settings."
            case .changed: return "The saved model changed. Reopen the picker to review it."
            case .unreadable: return "Couldn’t verify the saved thread settings."
            case .unconfirmed: return "Model change unconfirmed. Reload the saved settings before trying again."
            case .rejected(let code): return "Guardian rejected the model change (HTTP \(code))."
            }
        }
    }

    private struct Readback: Decodable {
        struct Thread: Decodable {
            let id: Int
            let thread_config: ScoutModelSelection?

            // An explicit null is an unconfigured thread. A missing field
            // cannot establish whether an explicit request would be honored.
            private enum CodingKeys: String, CodingKey { case id, thread_config }
            init(from decoder: Decoder) throws {
                let values = try decoder.container(keyedBy: CodingKeys.self)
                id = try values.decode(Int.self, forKey: .id)
                thread_config = try values.decode(ScoutModelSelection?.self, forKey: .thread_config)
            }
        }
        let ok: Bool
        let thread: Thread
    }

    private struct Receipt: Decodable {
        let ok: Bool
        let thread_id: Int
        let thread_config: ScoutModelSelection
    }

    func catalog(check: () throws -> Void) async throws -> [ScoutLLMCatalogSnapshot.Choice] {
        try check()
        let result = await ScoutLLMCatalogProbe.probe(endpoint: endpoint, apiKey: apiKey,
            accountSession: accountSession, beforeDispatch: check, session: session)
        try check()
        guard let snapshot = result.snapshot else {
            throw Failure.catalog(result.message)
        }
        return snapshot.choices
    }

    func savedModel(threadID: Int, check: () throws -> Void) async throws -> ScoutModelSelection? {
        let data = try await request(threadID, change: nil, check: check)
        guard let result = try? JSONDecoder().decode(Readback.self, from: data),
              result.ok, result.thread.id == threadID else { throw Failure.unreadable }
        return result.thread.thread_config
    }

    func changeSavedModel(threadID: Int, from previous: ScoutModelSelection, to pair: ScoutModelSelection,
                          check: () throws -> Void) async throws {
        guard try await catalog(check: check).contains(where: { $0.id == pair }) else { throw Failure.unavailable }
        guard try await savedModel(threadID: threadID, check: check) == previous else { throw Failure.changed }
        do {
            let data = try await request(threadID, change: pair, check: check)
            let result = try JSONDecoder().decode(Receipt.self, from: data)
            guard result.ok, result.thread_id == threadID, result.thread_config == pair,
                  try await savedModel(threadID: threadID, check: check) == pair else { throw Failure.unconfirmed }
        } catch Failure.rejected(let code) {
            throw Failure.rejected(code)
        } catch {
            throw Failure.unconfirmed
        }
    }

    private func request(_ id: Int, change: ScoutModelSelection?, check: () throws -> Void) async throws -> Data {
        try check()
        let base = endpoint.baseURL.trimmingCharacters(in: .whitespacesAndNewlines)
        guard id > 0, let url = URL(string: base)?.appendingPathComponent("api/chat/threads/\(id)") else {
            throw Failure.unreadable
        }
        var request = URLRequest(url: change == nil ? url : url.appendingPathComponent("config"),
                                 cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 5)
        if let change {
            request.httpMethod = "PATCH"
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try JSONEncoder().encode(change)
        }
        try await ScoutRequestAuthentication.prepare(to: &request, endpoint: endpoint, apiKey: apiKey,
                                                     accountSession: accountSession)
        try Task.checkCancellation()
        try check()
        let (data, response) = try await session.data(for: request)
        try check()
        guard let http = response as? HTTPURLResponse else { throw Failure.unreadable }
        try ScoutRequestAuthentication.validate(response: http, endpoint: endpoint, request: request)
        if change != nil, [400, 401, 403, 404, 409, 422].contains(http.statusCode) {
            throw Failure.rejected(http.statusCode)
        }
        guard http.statusCode == 200 else { throw Failure.unreadable }
        return data
    }
}
