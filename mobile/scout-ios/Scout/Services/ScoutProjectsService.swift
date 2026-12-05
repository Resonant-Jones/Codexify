import Foundation

enum ScoutSidebarThreadFilter {
    static func inProject(_ threads: [ScoutChatThreadSummary], projectID: Int?, projects: [ScoutProject],
                          source: String, searchText: String) -> [ScoutChatThreadSummary] {
        let knownIDs = Set(projects.map(\.id))
        let generalID = ScoutProject.sidebarDefault(in: projects)?.id
        let bucketThreads = threads.filter { thread in
            let bucket = thread.project_id.flatMap { knownIDs.contains($0) ? $0 : nil } ?? generalID
            return bucket == projectID
        }
        return withoutProjects(bucketThreads, source: source, searchText: searchText)
    }

    static func withoutProjects(_ threads: [ScoutChatThreadSummary], source: String, searchText: String) -> [ScoutChatThreadSummary] {
        let query = searchText.trimmingCharacters(in: .whitespacesAndNewlines)
        return threads.filter { thread in
            thread.archived_at == nil && (source == "all" || thread.origin_system == source) &&
                (query.isEmpty || (thread.title ?? "Untitled").localizedCaseInsensitiveContains(query))
        }
    }
}

struct ScoutProject: Decodable, Identifiable, Equatable {
    let id: Int
    let name: String
    let icon: String?
    let system_role: String?
    let archived_at: String?

    var isGeneral: Bool { system_role == "general" }

    static func general(in projects: [Self]?) -> Self? {
        guard let matches = projects?.filter({ $0.isGeneral && $0.archived_at == nil }),
              matches.count == 1 else { return nil }
        return matches.first
    }

    static func sidebarDefault(in projects: [Self]?) -> Self? {
        guard let projects else { return nil }
        if projects.contains(where: \.isGeneral) { return general(in: projects) }

        // Preserve navigation on older listings that omit the built-in role.
        let legacy = projects.filter {
            $0.system_role == nil && $0.archived_at == nil &&
                ["general", "loose threads"].contains($0.name.trimmingCharacters(in: .whitespacesAndNewlines).lowercased())
        }
        return legacy.count == 1 ? legacy.first : nil
    }

    static func forConversation(threadID: Int, threads: [ScoutChatThreadSummary]?, projects: [Self]?) -> Self? {
        guard let projectID = threads?.first(where: { $0.id == threadID })?.project_id else { return nil }
        return projects?.first { $0.id == projectID }
    }

    static func active(_ projectID: Int?, in projects: [Self]?) -> Self? {
        guard let projectID else { return nil }
        return projects?.first { $0.id == projectID && $0.archived_at == nil }
    }
}

struct ScoutProjectSelection {
    struct DraftSubmission {
        let projectID: Int?
    }

    private enum DraftIntent {
        case awaitingProjects
        case guardianDefault
        case project(Int)
    }

    private(set) var sidebarProjectID: Int?
    private var draftIntent: DraftIntent = .awaitingProjects

    var draftProjectID: Int? {
        guard case let .project(id) = draftIntent else { return nil }
        return id
    }

    mutating func selectSidebarProject(_ projectID: Int?) {
        sidebarProjectID = projectID
    }

    mutating func selectDraftProject(_ projectID: Int) {
        draftIntent = .project(projectID)
    }

    mutating func reconcileSidebar(in projects: [ScoutProject]) {
        guard ScoutProject.active(sidebarProjectID, in: projects) == nil else { return }
        sidebarProjectID = ScoutProject.sidebarDefault(in: projects)?.id
    }

    mutating func beginDraft(in projects: [ScoutProject]?) {
        guard let projects else {
            draftIntent = .awaitingProjects
            return
        }
        let project = ScoutProject.active(sidebarProjectID, in: projects) ?? ScoutProject.sidebarDefault(in: projects)
        draftIntent = project.map { .project($0.id) } ?? .guardianDefault
    }

    mutating func resolveDraftDefaultIfNeeded(in projects: [ScoutProject]) {
        // A draft created before Projects load resolves its default once.
        guard case .awaitingProjects = draftIntent else { return }
        draftIntent = ScoutProject.sidebarDefault(in: projects).map { .project($0.id) } ?? .guardianDefault
    }

    func draftProject(in projects: [ScoutProject]?) -> ScoutProject? {
        ScoutProject.active(draftProjectID, in: projects)
    }

    func captureDraftSubmission(in projects: [ScoutProject]?) -> DraftSubmission? {
        guard let draftProjectID else { return DraftSubmission(projectID: nil) }
        guard draftProject(in: projects) != nil else { return nil }
        return DraftSubmission(projectID: draftProjectID)
    }
}

struct ScoutProjectsResult {
    let projects: [ScoutProject]?
    let message: String?
}

struct ScoutProjectEdit: Encodable {
    private enum IconChange {
        case set(String)
        case clear
    }

    let projectID: Int
    private let name: String?
    private let icon: IconChange?

    var isEmpty: Bool { name == nil && icon == nil }
    var hasBlankName: Bool { name == "" }

    init(project: ScoutProject, name inputName: String, iconInput: String?) {
        projectID = project.id
        let trimmedName = inputName.trimmingCharacters(in: .whitespacesAndNewlines)
        name = inputName == project.name || trimmedName == project.name ? nil : trimmedName

        guard project.system_role == nil, let iconInput else {
            icon = nil
            return
        }
        let trimmedIcon = iconInput.trimmingCharacters(in: .whitespacesAndNewlines)
        if iconInput.utf8.elementsEqual((project.icon ?? "").utf8)
            || trimmedIcon.utf8.elementsEqual((project.icon ?? "").utf8) {
            icon = nil
        } else {
            icon = trimmedIcon.isEmpty ? .clear : .set(trimmedIcon)
        }
    }

    private enum CodingKeys: String, CodingKey { case name, icon }

    func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        try container.encodeIfPresent(name, forKey: .name)
        switch icon {
        case .set(let emoji): try container.encode(emoji, forKey: .icon)
        case .clear: try container.encodeNil(forKey: .icon)
        case nil: break
        }
    }

    func matches(_ project: ScoutProject) -> Bool {
        guard name == nil || project.name == name else { return false }
        switch icon {
        case .set(let emoji): return project.icon?.utf8.elementsEqual(emoji.utf8) == true
        case .clear: return project.icon == nil
        case nil: return true
        }
    }
}

struct ScoutProjectsService {
    private struct ResponseStatus: Decodable {
        let ok: Bool?
        let issue: String?

        enum CodingKeys: String, CodingKey { case ok, detail, message, error }

        init(from decoder: Decoder) throws {
            let values = try decoder.container(keyedBy: CodingKeys.self)
            ok = try? values.decode(Bool.self, forKey: .ok)
            issue = (try? values.decode(String.self, forKey: .detail))
                ?? (try? values.decode(String.self, forKey: .message))
                ?? (try? values.decode(String.self, forKey: .error))
        }
    }

    private struct ProjectList: Decodable { let projects: [ScoutProject] }

    private struct RequestFailure: LocalizedError {
        let message: String
        var errorDescription: String? { message }
    }

    static func request(endpoint: ScoutEndpointProfile, apiKey: String?, name: String? = nil, icon: String? = nil,
                        session: URLSession = .scoutAuthenticated) async -> ScoutProjectsResult {
        do {
            guard let name else {
                return ScoutProjectsResult(projects: try await list(endpoint: endpoint, apiKey: apiKey, session: session), message: nil)
            }
            var body = ["name": name]
            body["icon"] = icon
            let data = try await send(endpoint: endpoint, apiKey: apiKey, session: session,
                                      method: "POST", body: JSONEncoder().encode(body))
            guard let project = try? JSONDecoder().decode(ScoutProject.self, from: data) else {
                return ScoutProjectsResult(projects: nil, message: "Could not read the created project.")
            }
            let warning = icon != nil && project.icon != icon ? "Project created. Guardian did not confirm the icon." : nil
            return ScoutProjectsResult(projects: [project], message: warning)
        } catch {
            return ScoutProjectsResult(projects: nil, message: requestMessage(for: error))
        }
    }

    static func update(_ edit: ScoutProjectEdit, endpoint: ScoutEndpointProfile, apiKey: String?,
                       session: URLSession = .scoutAuthenticated,
                       isCurrent: @escaping @MainActor () -> Bool = { true }) async -> ScoutProjectsResult {
        guard !edit.hasBlankName else {
            return ScoutProjectsResult(projects: nil, message: "Enter a Project name.")
        }
        guard !edit.isEmpty else {
            return ScoutProjectsResult(projects: nil, message: "There are no Project changes to save.")
        }

        do {
            let data = try await send(endpoint: endpoint, apiKey: apiKey, session: session,
                                      method: "PATCH", projectID: edit.projectID, body: JSONEncoder().encode(edit),
                                      isCurrent: isCurrent)
            let acknowledgment = try? JSONDecoder().decode(ResponseStatus.self, from: data)
            guard acknowledgment?.ok == true else {
                return ScoutProjectsResult(projects: nil, message: acknowledgment?.issue
                    ?? "Guardian did not acknowledge the Project update.")
            }
        } catch {
            return ScoutProjectsResult(projects: nil, message: requestMessage(for: error))
        }

        do {
            let projects = try await list(endpoint: endpoint, apiKey: apiKey, session: session, isCurrent: isCurrent)
            let matches = projects.filter { $0.id == edit.projectID }
            guard matches.count == 1, let saved = matches.first else {
                return ScoutProjectsResult(projects: nil, message: "Guardian accepted the update, but the Project could not be identified in the Project list.")
            }
            guard edit.matches(saved) else {
                return ScoutProjectsResult(projects: nil, message: "Guardian accepted the update, but the Project list did not match your changes.")
            }
            return ScoutProjectsResult(projects: [saved], message: nil)
        } catch {
            return ScoutProjectsResult(projects: nil, message: "Guardian accepted the update, but readback failed. \(error.localizedDescription)")
        }
    }

    private static func list(endpoint: ScoutEndpointProfile, apiKey: String?, session: URLSession,
                             isCurrent: @escaping @MainActor () -> Bool = { true }) async throws -> [ScoutProject] {
        let data = try await send(endpoint: endpoint, apiKey: apiKey, session: session, method: "GET", isCurrent: isCurrent)
        if let projects = try? JSONDecoder().decode([ScoutProject].self, from: data) { return projects }
        return try JSONDecoder().decode(ProjectList.self, from: data).projects
    }

    private static func send(endpoint: ScoutEndpointProfile, apiKey: String?, session: URLSession, method: String,
                             projectID: Int? = nil, body: Data? = nil,
                             isCurrent: @escaping @MainActor () -> Bool = { true }) async throws -> Data {
        let base = endpoint.baseURL.trimmingCharacters(in: .whitespacesAndNewlines).trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        let path = projectID.map { "/api/projects/\($0)" } ?? "/api/projects"
        guard let url = URL(string: base + path), url.host != nil else {
            throw RequestFailure(message: "Malformed projects URL.")
        }
        var request = URLRequest(url: url)
        request.timeoutInterval = 5
        request.httpMethod = method
        request.httpBody = body
        if body != nil {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        try await ScoutRequestAuthentication.prepare(to: &request, endpoint: endpoint, apiKey: apiKey)
        try Task.checkCancellation()
        guard await isCurrent() else { throw CancellationError() }
        let (data, response) = try await session.data(for: request)
        try Task.checkCancellation()
        guard await isCurrent() else { throw CancellationError() }
        guard let http = response as? HTTPURLResponse else {
            throw RequestFailure(message: "Unexpected projects response.")
        }
        try ScoutRequestAuthentication.validate(response: http, endpoint: endpoint, request: request)
        guard (200..<300).contains(http.statusCode) else {
            let rejection = try? JSONDecoder().decode(ResponseStatus.self, from: data)
            throw RequestFailure(message: rejection?.issue ?? "Projects request returned HTTP \(http.statusCode).")
        }
        return data
    }

    private static func requestMessage(for error: Error) -> String {
        (error as? RequestFailure)?.message ?? "Projects request failed: \(error.localizedDescription)"
    }
}
