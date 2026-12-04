import Foundation

struct ScoutThreadTasksResult {
    let httpStatus: Int?
    let tasks: [ScoutTaskReceiptSummary]?
    let message: String
}

struct ScoutThreadTasksProbe {

    static func probe(
        endpoint: ScoutEndpointProfile,
        threadId: Int,
        apiKey: String? = nil,
        accountSession: ScoutAccountSession? = nil,
        session: URLSession = .scoutAuthenticated
    ) async -> ScoutThreadTasksResult {
        var urlString = endpoint.baseURL.trimmingCharacters(in: .whitespacesAndNewlines)

        guard !urlString.isEmpty else {
            return ScoutThreadTasksResult(
                httpStatus: nil, tasks: nil, message: "Base URL is empty."
            )
        }

        if urlString.hasSuffix("/") {
            urlString = String(urlString.dropLast())
        }
        urlString += "/api/chat/threads/\(threadId)/tasks"

        guard let url = URL(string: urlString),
              let scheme = url.scheme, !scheme.isEmpty,
              url.host != nil else {
            return ScoutThreadTasksResult(
                httpStatus: nil, tasks: nil, message: "Malformed tasks URL."
            )
        }

        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.timeoutInterval = 5

        do {
            try await ScoutRequestAuthentication.prepare(to: &request, endpoint: endpoint, apiKey: apiKey, accountSession: accountSession)
            let (data, response) = try await session.data(for: request)
            if let http = response as? HTTPURLResponse {
                try ScoutRequestAuthentication.validate(response: http, endpoint: endpoint, request: request)
            }

            guard let httpResponse = response as? HTTPURLResponse else {
                return ScoutThreadTasksResult(
                    httpStatus: nil, tasks: nil, message: "Unexpected response type."
                )
            }

            let statusCode = httpResponse.statusCode

            switch statusCode {
            case 200..<300:
                let decoded = try? JSONDecoder().decode(ScoutThreadTasksResponse.self, from: data)
                let count = decoded?.tasks?.count ?? 0
                return ScoutThreadTasksResult(
                    httpStatus: statusCode,
                    tasks: decoded?.tasks,
                    message: count > 0 ? "\(count) task receipt(s)." : "No task receipts for this thread."
                )
            case 401, 403:
                return ScoutThreadTasksResult(
                    httpStatus: statusCode, tasks: nil,
                    message: "Authentication required (HTTP \(statusCode))."
                )
            default:
                return ScoutThreadTasksResult(
                    httpStatus: statusCode, tasks: nil,
                    message: "Tasks request returned HTTP \(statusCode)."
                )
            }
        } catch let error as URLError where error.code == .timedOut {
            return ScoutThreadTasksResult(
                httpStatus: nil, tasks: nil, message: "Tasks request timed out."
            )
        } catch {
            return ScoutThreadTasksResult(
                httpStatus: nil, tasks: nil,
                message: "Tasks request failed: \(error.localizedDescription)"
            )
        }
    }
}
