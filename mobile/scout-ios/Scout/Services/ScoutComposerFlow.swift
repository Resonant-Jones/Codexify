import Foundation
import Combine

/// Volatile client orchestration only. These phases are UI state, not new runtime tokens.
/// Vault owns message IDs and task outcomes; an uncertain write is never replayed here.
@MainActor
final class ScoutComposerFlow: ObservableObject {
    struct Scope: Equatable {
        let connection: ScoutConnectionIdentity
        // A nil thread ID is a new, not-yet-persisted conversation.
        let threadID: Int?
        let accountGeneration: Int
        let draftID: UUID?

        init(connection: ScoutConnectionIdentity, threadID: Int?, accountGeneration: Int, draftID: UUID? = nil) {
            self.connection = connection
            self.threadID = threadID
            self.accountGeneration = accountGeneration
            self.draftID = draftID
        }
    }
    enum Phase: Equatable {
        case idle, saving, configuringModel, requesting, pending
        case messageRejected, modelUnconfirmed, responseRejected, unconfirmed
    }

    enum ReplyProgress: String {
        case preparing = "AWAITING_FIRST_TOKEN"
        case writing = "STREAMING"
    }

    private struct ReplyChunk: Decodable {
        let task_id: String
        let thread_id: Int
        let delta: String
    }

    @Published var draft = ""
    @Published var optionsPresented = false
    @Published private(set) var phase = Phase.idle
    @Published private(set) var status: String?
    @Published private(set) var replyProgress: ReplyProgress?
    @Published private(set) var provisionalReply = ""
    @Published private(set) var acceptedMessageID: Int?
    @Published private(set) var taskID: String?
    private(set) var scope: Scope?
    private var revision = 0
    private var finishingResponse: UUID?
    private(set) var completedReplyMessageID: Int?
    private var lastReplyChunk: ScoutTaskEvent.StreamID?
    private var bufferedReply = ""
    private var replyUpdate: Task<Void, Never>?

    var isWorking: Bool { phase == .saving || phase == .configuringModel || phase == .requesting }
    var isWaitingForReply: Bool { phase == .requesting || (phase == .pending && status == nil) }
    var canWrite: Bool { phase == .idle || phase == .messageRejected || phase == .modelUnconfirmed }
    var canSubmit: Bool { canWrite && !draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
    var canRequestResponse: Bool { phase == .idle || phase == .responseRejected }
    var isError: Bool {
        phase == .messageRejected || phase == .modelUnconfirmed || phase == .responseRejected || phase == .unconfirmed
    }

    func select(_ scope: Scope?) {
        guard self.scope != scope else { return }
        revision += 1
        finishingResponse = nil
        self.scope = scope
        draft = ""
        optionsPresented = false
        phase = .idle
        status = nil
        replyProgress = nil
        resetProvisionalReply()
        acceptedMessageID = nil
        taskID = nil
    }

    func report(_ message: String) { status = message }

    /// Move an accepted first message into its canonical thread without losing
    /// the response state that is already being observed by the composer.
    @discardableResult
    func promoteDraft(from draftScope: Scope, to threadScope: Scope) -> Bool {
        guard scope == draftScope, draftScope.threadID == nil,
              let threadID = threadScope.threadID, threadID > 0, threadScope.draftID == nil,
              draftScope.connection == threadScope.connection,
              draftScope.accountGeneration == threadScope.accountGeneration,
              acceptedMessageID != nil, !isWorking else { return false }
        revision += 1
        scope = threadScope
        return true
    }

    /// Freeze draft intent before the first write, then promote the accepted
    /// thread whether its configuration confirmed or needs reconciliation.
    func submitDraft(scope: Scope, account: String, modelSelection: ScoutModelSelectionState,
                     messageOnly: Bool = false, isCurrent: @escaping () -> Bool,
                     create: (String) async -> ScoutFirstMessageResult,
                     complete: (Int) async -> ScoutCompleteThreadResult) async -> ScoutFirstMessageResult? {
        guard self.scope == scope, scope.threadID == nil, scope.draftID != nil,
              canSubmit, isCurrent(), !Task.isCancelled else { return nil }
        let draftScope = ScoutModelSelectionScope(composerScope: scope)
        let intent = modelSelection.draftIntent.flatMap { $0.scope == draftScope ? $0 : nil }
        guard intent == nil || intent?.account == account else {
            report("The account changed. Choose a model for the current account before sending.")
            return nil
        }
        var created: ScoutFirstMessageResult?
        var threadScope: Scope?
        var confirmation: ScoutThreadModelSnapshot?
        let configure: (() async -> Bool)? = intent.map { intent in
            {
                guard let modelScope = ScoutModelSelectionScope(composerScope: threadScope) else { return false }
                confirmation = await modelSelection.configureNewThread(intent, scope: modelScope, isCurrent: isCurrent)
                return confirmation != nil
            }
        }

        await submit(scope: scope, messageOnly: messageOnly, isCurrent: isCurrent, save: { text in
            let result = await create(text)
            if let threadID = result.threadID, threadID > 0, let messageID = result.messageID, messageID > 0 {
                created = result
                threadScope = .init(connection: scope.connection, threadID: threadID, accountGeneration: scope.accountGeneration)
            }
            return .init(httpStatus: result.httpStatus, messageId: created?.messageID, message: result.message)
        }, configure: configure, complete: {
            guard let threadID = threadScope?.threadID else {
                return .init(httpStatus: nil, taskId: nil, turnId: nil, messagesUrl: nil, traceUrl: nil,
                             acceptanceStatus: nil, message: "New thread was not confirmed.")
            }
            return await complete(threadID)
        })

        guard let created, let threadScope, acceptedMessageID == created.messageID, isCurrent(),
              promoteDraft(from: scope, to: threadScope) else { return nil }
        if let draftScope, let modelScope = ScoutModelSelectionScope(composerScope: threadScope) {
            modelSelection.promoteDraft(from: draftScope, to: modelScope, confirmed: confirmation, choice: intent?.choice)
        }
        return created
    }

    func submit(scope: Scope, messageOnly: Bool = false,
                isCurrent: () -> Bool,
                save: (String) async -> ScoutSendMessageResult,
                configure: (() async -> Bool)? = nil,
                complete: () async -> ScoutCompleteThreadResult) async {
        guard self.scope == scope, canSubmit, isCurrent(), !Task.isCancelled else { return }
        let text = draft, ticket = revision
        phase = .saving // Set before suspension: repeated taps cannot dispatch another write.
        status = "Sending message…"
        acceptedMessageID = nil
        taskID = nil
        let result = await save(text)
        guard stillCurrent(scope, ticket: ticket, isCurrent: isCurrent, allowCancelled: true) else { return }
        guard let code = result.httpStatus, [200, 201].contains(code), let id = result.messageId, id > 0 else {
            phase = Self.isRejection(result.httpStatus) ? .messageRejected : .unconfirmed
            status = phase == .messageRejected ? "Message was not accepted. \(result.message)" : "Message acceptance is unconfirmed. Check the conversation before sending again. \(result.message)"
            return // Keep the exact draft. No completion or automatic retry.
        }
        acceptedMessageID = id
        if draft == text { draft = "" }
        if let configure {
            phase = .configuringModel
            status = "Message saved. Confirming model…"
            let confirmed = await configure()
            guard stillCurrent(scope, ticket: ticket, isCurrent: isCurrent, allowCancelled: true) else { return }
            guard confirmed else {
                phase = .modelUnconfirmed
                status = "Message saved. Model configuration isn’t confirmed. Open Model to continue."
                return
            }
        }
        if messageOnly {
            phase = .idle
            status = "Message saved. No response requested."
            return
        }
        guard !Task.isCancelled else {
            phase = .responseRejected
            status = "Message saved. Interaction interrupted before the response request. Request a response from message options; the message will not be sent again."
            return
        }
        await request(scope: scope, ticket: ticket, isCurrent: isCurrent, complete: complete)
    }

    func modelConfigurationConfirmed(scope: Scope) {
        guard self.scope == scope, phase == .modelUnconfirmed else { return }
        phase = .idle
        status = "Message saved. Model confirmed."
    }

    /// Existing completion-only operation. Recovery never calls the message writer.
    func requestResponse(scope: Scope, isCurrent: () -> Bool,
                         complete: () async -> ScoutCompleteThreadResult) async {
        guard self.scope == scope, canRequestResponse, isCurrent(), !Task.isCancelled else { return }
        await request(scope: scope, ticket: revision, isCurrent: isCurrent, complete: complete)
    }

    private func request(scope: Scope, ticket: Int, isCurrent: () -> Bool,
                         complete: () async -> ScoutCompleteThreadResult) async {
        guard stillCurrent(scope, ticket: ticket, isCurrent: isCurrent) else { return }
        phase = .requesting
        status = nil
        replyProgress = nil
        resetProvisionalReply()
        let result = await complete()
        guard stillCurrent(scope, ticket: ticket, isCurrent: isCurrent, allowCancelled: true) else { return }
        if let code = result.httpStatus, (200..<300).contains(code),
           let id = result.taskId, !id.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            taskID = id
            phase = .pending
            status = result.acceptanceStatus == "accepted_degraded"
                ? "Response accepted; task visibility may be delayed."
                : nil
        } else {
            phase = Self.isRejection(result.httpStatus) ? .responseRejected : .unconfirmed
            status = (acceptedMessageID == nil ? "" : "Message saved. ") +
                (phase == .responseRejected ? "Response was not accepted. " : "Response acceptance is unconfirmed. Check thread details before requesting again. ") + result.message
        }
    }

    private func stillCurrent(_ scope: Scope, ticket: Int, isCurrent: () -> Bool, allowCancelled: Bool = false) -> Bool {
        guard self.scope == scope, revision == ticket else { return false }
        guard isCurrent() else { select(nil); return false }
        guard allowCancelled || !Task.isCancelled else {
            phase = .unconfirmed
            status = "Interaction interrupted. A dispatched operation may have succeeded; check the conversation. Nothing was retried."
            return false
        }
        return true
    }

    func observeProgress(_ event: ScoutTaskEvent, taskID: String, scope: Scope) {
        guard self.scope == scope, self.taskID == taskID, phase == .pending,
              event.eventType == "task.state", let payload = event.parsedData,
              payload["task_id"] as? String == taskID,
              let threadID = scope.threadID, payload["thread_id"] as? Int == threadID,
              let state = payload["state"] as? String, let progress = ReplyProgress(rawValue: state),
              replyProgress != progress else { return }
        replyProgress = progress
    }

    func observeReplyChunk(_ event: ScoutTaskEvent, taskID: String, scope: Scope) {
        guard isPending(taskID: taskID, scope: scope), finishingResponse == nil,
              completedReplyMessageID == nil, event.eventType == "task.chunk",
              let id = event.eventId.flatMap(ScoutTaskEvent.StreamID.init),
              lastReplyChunk.map({ id > $0 }) ?? true,
              let data = event.data, let chunk = try? JSONDecoder().decode(ReplyChunk.self, from: Data(data.utf8)),
              chunk.task_id == taskID, chunk.thread_id == scope.threadID, !chunk.delta.isEmpty else { return }
        lastReplyChunk = id
        if provisionalReply.isEmpty {
            provisionalReply = chunk.delta
            return
        }
        bufferedReply += chunk.delta
        guard replyUpdate == nil else { return }
        // Publish the first chunk immediately, then coalesce small deltas.
        replyUpdate = Task { [weak self] in
            do { try await Task.sleep(for: .milliseconds(50)) } catch { return }
            guard let self else { return }
            provisionalReply += bufferedReply
            bufferedReply = ""
            replyUpdate = nil
        }
    }

    private func resetProvisionalReply() {
        discardProvisionalReply()
        lastReplyChunk = nil
        completedReplyMessageID = nil
    }

    func discardProvisionalReply() {
        replyUpdate?.cancel()
        replyUpdate = nil
        bufferedReply = ""
        provisionalReply = ""
    }

    func observationEnded(taskID: String, scope: Scope) {
        guard self.scope == scope, self.taskID == taskID, phase == .pending else { return }
        status = "Response outcome is unconfirmed. Check response status; nothing was retried."
    }

    func isPending(taskID: String, scope: Scope) -> Bool {
        self.scope == scope && self.taskID == taskID && phase == .pending
    }

    /// Reconcile the accepted task using read-only operations. A completed receipt
    /// remains pending here until the canonical messages have been read successfully.
    func recoverResponse(
        taskID: String, scope: Scope,
        retryDelays: [Duration] = [.seconds(1), .seconds(2), .seconds(4), .seconds(8)]
            + Array(repeating: .seconds(10), count: 28),
        isCurrent: () -> Bool,
        readReceipts: () async -> ScoutThreadTasksResult,
        refreshMessages: () async -> ScoutConversationState.RefreshOutcome?
    ) async {
        var delays = retryDelays.makeIterator()
        while isPending(taskID: taskID, scope: scope), isCurrent(), !Task.isCancelled {
            let result = await readReceipts()
            guard isPending(taskID: taskID, scope: scope), isCurrent(), !Task.isCancelled else { return }
            if let code = result.httpStatus, [400, 401, 403, 404, 422].contains(code) { return }
            if let event = result.tasks?.first(where: { $0.task_id == taskID })?.event_type,
               await finishResponse(event, taskID: taskID, scope: scope, isCurrent: isCurrent,
                                    refreshMessages: refreshMessages) { return }
            guard let delay = delays.next() else { return }
            do { try await Task.sleep(for: delay) } catch { return }
        }
    }

    @discardableResult
    func finishResponse(
        _ event: String, taskID: String, scope: Scope, messageID: Int? = nil, isCurrent: () -> Bool,
        refreshMessages: () async -> ScoutConversationState.RefreshOutcome?
    ) async -> Bool {
        guard isPending(taskID: taskID, scope: scope), isCurrent(), !Task.isCancelled else { return false }
        guard event == "task.completed" else { return terminal(event, taskID: taskID, scope: scope) }
        if let messageID, messageID > 0 { completedReplyMessageID = messageID }
        guard finishingResponse == nil else { return false }
        let ticket = UUID()
        finishingResponse = ticket
        defer { if finishingResponse == ticket { finishingResponse = nil } }
        guard case .refreshed? = await refreshMessages(), isCurrent(), !Task.isCancelled,
              finishingResponse == ticket, terminal(event, taskID: taskID, scope: scope) else { return false }
        status = "Task completed. Messages refreshed."
        return true
    }

    @discardableResult
    func terminal(_ event: String, taskID: String, scope: Scope) -> Bool {
        guard self.scope == scope, self.taskID == taskID, phase == .pending else { return false }
        switch event {
        case "task.completed": status = "Guardian reported completion."
        case "task.failed": status = "Response failed. No assistant message was synthesized."
        case "task.cancelled": status = "Response cancelled. No assistant message was synthesized."
        default: return false
        }
        replyProgress = nil
        resetProvisionalReply()
        phase = .idle
        return true
    }

    private static func isRejection(_ code: Int?) -> Bool {
        // Timeout/429/5xx do not prove absence of accepted work. No replay is offered.
        guard let code else { return false }
        return [400, 401, 403, 404, 422].contains(code)
    }
}
