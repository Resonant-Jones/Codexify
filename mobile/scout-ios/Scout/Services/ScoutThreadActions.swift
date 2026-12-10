import Foundation
import CryptoKit

// A projection/reference only. Guardian remains the authority for every operation.
struct ScoutThreadReference: Equatable {
    let id: String
    let threadID: Int
    let title: String
    let node: String
}

struct ScoutProjectReference {
    let id: String
    let project: ScoutProject
    let node: String
}

enum ScoutThreadActionError: LocalizedError, Equatable {
    case configureConnection, authenticationRequired, changedConnection, unavailableReference
    case incompleteCatalog, invalidResponse, readFailed, uncertainWrite, emptyTitle
    case unavailableProject, emptyMessage, conflictingDestinations, messageUnconfirmed, replyUnconfirmed
    case unavailableLibraryItem, incompleteLibrary

    var errorDescription: String? {
        switch self {
        case .configureConnection: return "Select a valid connection in Scout Settings."
        case .authenticationRequired: return "Authenticate the selected connection in Scout Settings."
        case .changedConnection: return "The connection or account changed. Open Scout to check the selected node. A dispatched write may have succeeded; it was not retried."
        case .unavailableReference: return "This thread reference is unavailable on the selected connection."
        case .incompleteCatalog: return "Scout couldn't find this thread within the pages it could read. Open Scout to locate it."
        case .invalidResponse: return "Vault did not return a valid thread list."
        case .readFailed: return "The protected thread read failed. Check the selected connection in Scout."
        case .uncertainWrite: return "Thread creation could not be confirmed. Open Scout to check before retrying; no automatic retry was sent."
        case .emptyTitle: return "Enter a non-empty thread title."
        case .unavailableProject: return "This project is unavailable on the selected connection."
        case .emptyMessage: return "Enter or dictate a message."
        case .conflictingDestinations: return "Choose either a project for a new thread or an existing thread."
        case .messageUnconfirmed: return "Guardian could not confirm the message was saved. Check Scout before trying again."
        case .replyUnconfirmed: return "Guardian could not confirm the reply request. Check Scout before trying again."
        case .unavailableLibraryItem: return "This Library item is unavailable on the selected connection."
        case .incompleteLibrary: return "Scout couldn't find this item in the Library pages it could read. Open Library to look further."
        }
    }
}

enum ScoutReplyStatus: Equatable {
    case ready, failed, cancelled, pending, unconfirmed, outputUnavailable
}

struct ScoutThreadActionContext {
    let endpoint: ScoutEndpointProfile
    private let apiKey: String?
    private let accountSession: ScoutAccountSession?
    let scope: String

    init(endpoint: ScoutEndpointProfile, apiKey: String? = nil, accountSession: ScoutAccountSession? = nil) throws {
        let origin = try ScoutAccessOAuth.origin(for: endpoint)
        guard endpoint.isValidDraft else { throw ScoutThreadActionError.configureConnection }
        let path = URLComponents(string: endpoint.baseURL.trimmingCharacters(in: .whitespacesAndNewlines))?.percentEncodedPath ?? ""
        let basePath = path.hasSuffix("/") ? String(path.dropLast()) : path
        let principal: String
        switch endpoint.authenticationMode {
        case .localAPIKey:
            guard let apiKey, !apiKey.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                throw ScoutThreadActionError.authenticationRequired
            }
            principal = "operator-connection" // Never infer an account subject from a key.
            self.apiKey = apiKey
            self.accountSession = nil
        case .remoteSession:
            guard let accountSession else { throw ScoutThreadActionError.authenticationRequired }
            try accountSession.validate(for: endpoint)
            if origin == ScoutAccessOAuth.resource.absoluteString { try ScoutAccessOAuth.requireHosted(endpoint) }
            principal = "account:" + accountSession.userID
            self.apiKey = nil
            self.accountSession = accountSession
        }
        self.endpoint = endpoint
        // Unambiguous, non-secret scope. Credentials never contribute to entity identifiers.
        let metadata = [endpoint.id.uuidString, origin, basePath, endpoint.authenticationMode.rawValue, principal]
        scope = ScoutAccessOAuth.base64URL(Data(SHA256.hash(data: try JSONEncoder().encode(metadata))))
    }

    static func selected() throws -> Self {
        guard let data = UserDefaults.standard.data(forKey: "scout.activeEndpointProfile"),
              let endpoint = try? JSONDecoder().decode(ScoutEndpointProfile.self, from: data) else {
            throw ScoutThreadActionError.configureConnection
        }
        switch endpoint.authenticationMode {
        case .localAPIKey:
            return try Self(endpoint: endpoint, apiKey: ScoutKeychainStore().loadAPIKey(for: endpoint))
        case .remoteSession:
            return try Self(endpoint: endpoint, accountSession: ScoutAccountSessionStore().load(for: endpoint))
        }
    }

    func isCurrent(_ other: Self) -> Bool {
        scope == other.scope && apiKey == other.apiKey && accountSession?.token == other.accountSession?.token
    }

    func reference(id: Int, title: String?) -> ScoutThreadReference {
        ScoutThreadReference(id: "thread.v1." + scope + "." + String(id), threadID: id,
            title: title?.isEmpty == false ? title! : "Thread \(id)", node: endpoint.name)
    }

    func threadID(for reference: String) -> Int? {
        let prefix = "thread.v1." + scope + "."
        guard reference.hasPrefix(prefix), let id = Int(reference.dropFirst(prefix.count)), id > 0,
              reference == prefix + String(id) else { return nil }
        return id
    }

    fileprivate func list(offset: Int? = nil, session: URLSession) async -> ScoutGuardianThreadsResult {
        await ScoutGuardianThreadsProbe.probe(endpoint: endpoint, apiKey: apiKey, offset: offset,
                                             accountSession: accountSession, session: session)
    }

    fileprivate func projectReference(_ project: ScoutProject) -> ScoutProjectReference {
        .init(id: "project.v1.\(scope).\(project.id)", project: project, node: endpoint.name)
    }

    fileprivate func projects(session: URLSession) async -> [ScoutProject]? {
        await ScoutProjectsService.request(endpoint: endpoint, apiKey: apiKey, accountSession: accountSession,
                                           session: session).projects
    }

    fileprivate func firstMessage(_ text: String, photo: Data?, projectID: Int?, session: URLSession,
                                  beforeDispatch: () throws -> Void) async -> ScoutFirstMessageResult {
        await ScoutGuardianFirstMessageService.send(endpoint: endpoint, content: text, projectID: projectID,
                                                    apiKey: apiKey, accountSession: accountSession, photo: photo,
                                                    beforeDispatch: beforeDispatch, session: session)
    }

    fileprivate func send(_ text: String, photo: Data?, threadID: Int, session: URLSession,
                          beforeDispatch: () throws -> Void) async -> ScoutSendMessageResult {
        await ScoutGuardianSendMessageService.send(endpoint: endpoint, threadId: threadID, content: text,
                                                   apiKey: apiKey, accountSession: accountSession, photo: photo,
                                                   beforeDispatch: beforeDispatch, session: session)
    }

    fileprivate func requestReply(threadID: Int, session: URLSession,
                                  beforeDispatch: () throws -> Void) async -> ScoutCompleteThreadResult {
        await ScoutGuardianCompleteThreadService.complete(endpoint: endpoint, threadId: threadID, apiKey: apiKey,
                                                          accountSession: accountSession, beforeDispatch: beforeDispatch,
                                                          session: session)
    }

    fileprivate func tasks(threadID: Int, session: URLSession) async -> ScoutThreadTasksResult {
        await ScoutThreadTasksProbe.probe(endpoint: endpoint, threadId: threadID, apiKey: apiKey,
                                          accountSession: accountSession, session: session)
    }

    fileprivate func messages(threadID: Int, before: Int?, session: URLSession) async -> ScoutGuardianThreadMessagesResult {
        await ScoutGuardianThreadMessagesProbe.probe(endpoint: endpoint, threadId: threadID, apiKey: apiKey,
                                                     accountSession: accountSession, beforeMessageID: before,
                                                     session: session)
    }

    func library(session: URLSession = .scoutAuthenticated) -> ScoutLibraryService {
        ScoutLibraryService(endpoint: endpoint, apiKey: apiKey, accountSession: accountSession, session: session)
    }

    fileprivate func create(title: String, session: URLSession) async -> ScoutCreateThreadResult {
        await ScoutCreateThreadProbe.create(endpoint: endpoint, title: title, apiKey: apiKey, accountSession: accountSession, session: session)
    }
}

/// Device-local presentation state. The key contains only the existing
/// non-secret thread-action scope; credentials remain in the in-memory binding.
struct ScoutDockPreferences {
    struct Selection: Equatable {
        let scope: String
        let accountGeneration: Int

        fileprivate var storageKey: String { "scout.dock.order.v1." + scope }
    }

    struct Snapshot {
        let selection: Selection?
        let order: [ScoutDockShortcut]
        fileprivate let bindingIsCurrent: () -> Bool
    }

    private let defaults: UserDefaults
    private let bindingProvider: () -> (selection: Selection, isCurrent: () -> Bool)?

    init(
        defaults: UserDefaults = .standard,
        bindingProvider: @escaping () -> (selection: Selection, isCurrent: () -> Bool)?
    ) {
        self.defaults = defaults
        self.bindingProvider = bindingProvider
    }

    static var standard: Self {
        Self {
            guard let context = try? ScoutThreadActionContext.selected() else { return nil }
            let generation = UserDefaults.standard.integer(forKey: "scout.accountSessionGeneration")
            let selection = Selection(scope: context.scope, accountGeneration: generation)
            return (selection, {
                guard UserDefaults.standard.integer(forKey: "scout.accountSessionGeneration") == generation,
                      let current = try? ScoutThreadActionContext.selected() else { return false }
                return context.isCurrent(current)
            })
        }
    }

    func load() -> Snapshot {
        guard let binding = bindingProvider() else {
            return Snapshot(selection: nil, order: ScoutDockShortcut.defaultOrder, bindingIsCurrent: { false })
        }
        let data = defaults.data(forKey: binding.selection.storageKey)
        return Snapshot(selection: binding.selection,
                        order: Self.decode(data),
                        bindingIsCurrent: binding.isCurrent)
    }

    @discardableResult
    func save(_ order: [ScoutDockShortcut], from snapshot: Snapshot) -> Bool {
        guard let captured = snapshot.selection,
              let current = bindingProvider(),
              captured == current.selection,
              snapshot.bindingIsCurrent(),
              current.isCurrent(),
              let data = try? JSONEncoder().encode(Self.unique(order).map(\.id)) else { return false }
        defaults.set(data, forKey: captured.storageKey)
        return true
    }

    private static func decode(_ data: Data?) -> [ScoutDockShortcut] {
        guard let data, let identities = try? JSONDecoder().decode([String].self, from: data) else {
            return ScoutDockShortcut.defaultOrder
        }
        if identities.isEmpty { return [] }
        let eligible = unique(identities.compactMap(ScoutDockShortcut.init(rawValue:)).filter(\.isEligible))
        return eligible.isEmpty ? ScoutDockShortcut.defaultOrder : eligible
    }

    private static func unique(_ order: [ScoutDockShortcut]) -> [ScoutDockShortcut] {
        var seen: Set<ScoutDockShortcut> = []
        return order.filter { $0.isEligible && seen.insert($0).inserted }
    }
}

/// A disposable editing session; only a successful commit persists its order.
struct ScoutDockEditSession {
    private(set) var order: [ScoutDockShortcut]
    let snapshot: ScoutDockPreferences.Snapshot
    private(set) var isValid = true

    init(snapshot: ScoutDockPreferences.Snapshot) {
        self.snapshot = snapshot
        self.order = snapshot.order
    }

    mutating func invalidate() { isValid = false }
    mutating func reset() { guard isValid else { return }; order = ScoutDockShortcut.defaultOrder }
    mutating func remove(_ item: ScoutDockShortcut) { guard isValid else { return }; order.removeAll { $0 == item } }
    mutating func insert(_ item: ScoutDockShortcut, at index: Int) {
        guard isValid, item.isEligible else { return }
        order.removeAll { $0 == item }
        order.insert(item, at: min(max(index, 0), order.count))
    }
    mutating func move(_ item: ScoutDockShortcut, by offset: Int) {
        guard isValid, let index = order.firstIndex(of: item) else { return }
        let target = min(max(index + offset, 0), order.count - 1)
        guard target != index else { return }
        order.remove(at: index)
        order.insert(item, at: target)
    }
    func commit(using preferences: ScoutDockPreferences) -> Bool {
        isValid && preferences.save(order, from: snapshot)
    }
}

// Shared thread services plus selection checks; no App Intents, HTTP or auth implementation here.
struct ScoutThreadActions {
    let current: () throws -> ScoutThreadActionContext
    let session: URLSession

    init(current: @escaping () throws -> ScoutThreadActionContext = ScoutThreadActionContext.selected,
         session: URLSession = .scoutAuthenticated) {
        self.current = current
        self.session = session
    }

    func requireCurrent(_ captured: ScoutThreadActionContext) throws {
        // A removed/expired/locked credential also invalidates a suspended operation.
        guard let selected = try? current(), captured.isCurrent(selected) else {
            throw ScoutThreadActionError.changedConnection
        }
    }

    func list() async throws -> (threads: [ScoutThreadReference], hasMore: Bool) {
        let context = try current()
        return try await list(context: context)
    }

    private func list(context: ScoutThreadActionContext, offset: Int? = nil)
        async throws -> (threads: [ScoutThreadReference], hasMore: Bool) {
        try requireCurrent(context)
        let result = await context.list(offset: offset, session: session)
        try requireCurrent(context)
        guard result.httpStatus == 200 else { throw ScoutThreadActionError.readFailed }
        guard let threads = result.threads, threads.allSatisfy({ ($0.id ?? 0) > 0 }),
              Set(threads.compactMap(\.id)).count == threads.count else { throw ScoutThreadActionError.invalidResponse }
        // Absence of pagination metadata cannot prove a complete catalog.
        return (threads.map { context.reference(id: $0.id!, title: $0.title) }, result.hasMore ?? true)
    }

    func resolve(_ identifiers: [String]) async throws -> [ScoutThreadReference] {
        guard !identifiers.isEmpty else { return [] }
        return try await resolve(identifiers, context: current())
    }

    private func resolve(_ identifiers: [String], context: ScoutThreadActionContext) async throws -> [ScoutThreadReference] {
        guard identifiers.allSatisfy({ context.threadID(for: $0) != nil }) else {
            throw ScoutThreadActionError.unavailableReference
        }
        let wanted = Set(identifiers)
        let matches = try await matchingThreads(context: context, stopAfter: wanted.count) { wanted.contains($0.id) }
        let byID = Dictionary(uniqueKeysWithValues: matches.map { ($0.id, $0) })
        return identifiers.compactMap { byID[$0] }
    }

    func findThreads(_ query: String) async throws -> [ScoutThreadReference] {
        let query = query.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !query.isEmpty else { return [] }
        return try await matchingThreads(context: current()) { $0.title.localizedCaseInsensitiveContains(query) }
    }

    private func matchingThreads(context: ScoutThreadActionContext, stopAfter: Int? = nil,
                                 matches: (ScoutThreadReference) -> Bool) async throws -> [ScoutThreadReference] {
        var offset: Int?
        var seen: Set<String> = []
        var results: [ScoutThreadReference] = []
        for _ in 0..<10 {
            try Task.checkCancellation()
            let page = try await list(context: context, offset: offset)
            let newThreads = page.threads.filter { seen.insert($0.id).inserted }
            results.append(contentsOf: newThreads.filter(matches))
            if !page.hasMore || stopAfter == results.count { return results }
            guard !newThreads.isEmpty else { break }
            offset = (offset ?? 0) + page.threads.count
        }
        throw ScoutThreadActionError.incompleteCatalog
    }

    func projects() async throws -> [ScoutProjectReference] {
        try await projects(context: current())
    }

    func resolveProjects(_ ids: [String]) async throws -> [ScoutProjectReference] {
        guard !ids.isEmpty else { return [] }
        let context = try current()
        guard ids.allSatisfy({ $0.hasPrefix("project.v1.\(context.scope).") }) else {
            throw ScoutThreadActionError.unavailableProject
        }
        return try await projects(context: context).filter { ids.contains($0.id) }
    }

    private func projects(context: ScoutThreadActionContext) async throws -> [ScoutProjectReference] {
        try requireCurrent(context)
        let result = await context.projects(session: session)
        try requireCurrent(context)
        guard let result else { throw ScoutThreadActionError.readFailed }
        var ids: Set<Int> = []
        return result.filter { $0.id > 0 && $0.archived_at == nil && ids.insert($0.id).inserted }
            .map { context.projectReference($0) }
    }

    private func project(_ id: String, context: ScoutThreadActionContext) async throws -> ScoutProjectReference {
        guard id.hasPrefix("project.v1.\(context.scope)."),
              let result = try await projects(context: context).first(where: { $0.id == id }) else {
            throw ScoutThreadActionError.unavailableProject
        }
        return result
    }

    private func thread(_ id: String, context: ScoutThreadActionContext) async throws -> ScoutThreadReference {
        guard let result = try await resolve([id], context: context).first else {
            throw ScoutThreadActionError.unavailableReference
        }
        return result
    }

    func shortcutDestination(threadID: String?, projectID: String?) async throws
        -> (scope: String, thread: ScoutThreadReference?, project: ScoutProjectReference?) {
        guard threadID == nil || projectID == nil else { throw ScoutThreadActionError.conflictingDestinations }
        let context = try current()
        if let threadID {
            return (context.scope, try await thread(threadID, context: context), nil)
        }
        if let projectID {
            return (context.scope, nil, try await project(projectID, context: context))
        }
        return (context.scope, nil, nil)
    }

    private func messageText(_ text: String, photo: Data?) throws -> String {
        let text = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty || photo != nil else { throw ScoutThreadActionError.emptyMessage }
        return text
    }

    private func checkDispatch(_ context: ScoutThreadActionContext) throws {
        try Task.checkCancellation()
        try requireCurrent(context)
    }

    func saveFirstMessage(_ text: String, projectID: String?, photo: Data? = nil,
                          confirm: (String, String) async throws -> Void) async throws -> ScoutThreadReference {
        let text = try messageText(text, photo: photo)
        let context = try current()
        let destination: ScoutProjectReference?
        if let projectID {
            destination = try await project(projectID, context: context)
        } else {
            destination = nil
        }
        try await confirm(context.endpoint.name, destination?.project.name ?? "General")
        try checkDispatch(context)
        if let projectID { _ = try await project(projectID, context: context) }
        let result = await context.firstMessage(text, photo: photo, projectID: destination?.project.id, session: session) {
            try checkDispatch(context)
        }
        try requireCurrent(context)
        guard let status = result.httpStatus, [200, 201].contains(status),
              let id = result.threadID, id > 0, let messageID = result.messageID, messageID > 0 else {
            throw ScoutThreadActionError.messageUnconfirmed
        }
        return context.reference(id: id, title: result.threadTitle)
    }

    func sendMessage(_ text: String, threadID: String, photo: Data? = nil,
                     confirm: (ScoutThreadReference) async throws -> Void) async throws -> ScoutThreadReference {
        let text = try messageText(text, photo: photo)
        let context = try current()
        let target = try await thread(threadID, context: context)
        try await confirm(target)
        try checkDispatch(context)
        let result = await context.send(text, photo: photo, threadID: target.threadID, session: session) { try checkDispatch(context) }
        try requireCurrent(context)
        guard let status = result.httpStatus, [200, 201].contains(status),
              let messageID = result.messageId, messageID > 0 else { throw ScoutThreadActionError.messageUnconfirmed }
        return target
    }

    func requestReply(threadID: String, confirm: (ScoutThreadReference) async throws -> Void) async throws -> String {
        let context = try current()
        let target = try await thread(threadID, context: context)
        try await confirm(target)
        try checkDispatch(context)
        let result = await context.requestReply(threadID: target.threadID, session: session) { try checkDispatch(context) }
        try requireCurrent(context)
        guard let status = result.httpStatus, (200..<300).contains(status),
              let taskID = result.taskId, !taskID.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            throw ScoutThreadActionError.replyUnconfirmed
        }
        return taskID
    }

    func checkReply(threadID: String, taskID: String?) async throws -> ScoutReplyStatus {
        let context = try current()
        guard let thread = context.threadID(for: threadID) else {
            throw ScoutThreadActionError.unavailableReference
        }

        let result = await context.tasks(threadID: thread, session: session)
        try requireCurrent(context)
        guard result.httpStatus == 200, let receipts = result.tasks else { throw ScoutThreadActionError.readFailed }
        let receipt: ScoutTaskReceiptSummary?
        if let taskID {
            let taskID = taskID.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !taskID.isEmpty else { return .unconfirmed }
            receipt = receipts.first { $0.task_id == taskID }
        } else {
            receipt = receipts.first
        }
        guard let receipt, receipt.task_id?.isEmpty == false else { return .unconfirmed }

        switch receipt.event_type {
        case "task.failed": return .failed
        case "task.cancelled": return .cancelled
        case "task.completed":
            guard let messageID = receipt.completed_message_id, messageID > 0 else { return .outputUnavailable }
            var before: Int?
            for _ in 0..<4 {
                try Task.checkCancellation()
                try requireCurrent(context)
                let read = await context.messages(threadID: thread, before: before, session: session)
                try requireCurrent(context)
                guard read.httpStatus == 200, let messages = read.messages else { break }
                if messages.contains(where: { $0.id == messageID && $0.role == "assistant" }) { return .ready }
                guard let oldest = messages.compactMap(\.id).min(), oldest > messageID,
                      before.map({ oldest < $0 }) ?? true else { break }
                before = oldest
            }
            return .outputUnavailable
        default:
            return receipt.state == "nonterminal" ? .pending : .unconfirmed
        }
    }

    func create(title: String, confirm: (ScoutThreadActionContext, String) async throws -> Void) async throws -> ScoutThreadReference {
        let title = title.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !title.isEmpty else { throw ScoutThreadActionError.emptyTitle }
        let context = try current()
        try await confirm(context, title)
        try Task.checkCancellation()
        try requireCurrent(context) // Confirmation may suspend while the app changes profile/account.
        let result = await context.create(title: title, session: session)
        try requireCurrent(context)
        // HTTP 202 is only acceptance, even if a response contains an identifier.
        guard let status = result.httpStatus, [200, 201].contains(status),
              let id = result.threadId ?? result.thread?.id, id > 0,
              result.thread?.id == nil || result.thread?.id == id else { throw ScoutThreadActionError.uncertainWrite }
        return context.reference(id: id, title: result.thread?.title ?? title)
    }
}
