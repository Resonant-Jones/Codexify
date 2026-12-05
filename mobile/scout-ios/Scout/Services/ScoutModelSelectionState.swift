import Combine
import Foundation

/// One active conversation projection. Write gates follow their scoped thread while
/// the user navigates so returning to a thread cannot race an earlier PATCH.
@MainActor
final class ScoutModelSelectionState: ObservableObject {
    enum Catalog {
        case idle, loading, loaded(ScoutModelChoicesSnapshot), failed(ScoutModelSelectionError)
    }

    enum ThreadRead: Equatable {
        case idle, loading, ready, failed(ScoutModelSelectionError)
    }

    enum Write: Equatable {
        case idle, pending, rejected
        // An acknowledged PATCH only needs readback. A lost receipt requires
        // the requested pair, since an older snapshot cannot settle the write.
        case uncertain(expected: ScoutModelBinding?)
        case initialSelectionRequired(expected: ScoutModelBinding)

        var blocksResponse: Bool {
            switch self {
            case .pending, .uncertain, .initialSelectionRequired: return true
            case .idle, .rejected: return false
            }
        }

        var allowsSelection: Bool {
            switch self {
            case .pending, .uncertain: return false
            case .idle, .rejected, .initialSelectionRequired: return true
            }
        }

        var requiredReadback: ScoutModelBinding? {
            switch self {
            case .uncertain(let expected): return expected
            case .initialSelectionRequired(let expected): return expected
            case .idle, .pending, .rejected: return nil
            }
        }
    }

    struct DraftIntent: Equatable {
        let scope: ScoutModelSelectionScope
        let account: String
        let choice: ScoutModelChoice
    }

    @Published private(set) var scope: ScoutModelSelectionScope?
    @Published private(set) var confirmed: ScoutThreadModelSnapshot?
    @Published private(set) var draftIntent: DraftIntent?
    @Published private(set) var effort = "default"
    @Published private(set) var threadRead = ThreadRead.idle
    @Published private(set) var catalog = Catalog.idle
    @Published private var writes: [ScoutModelSelectionScope: Write] = [:]
    private(set) var confirmedDisplayName: String?

    private let service: ScoutModelSelectionService
    private var visit = UUID()
    private var catalogRead: UUID?
    private var draftCatalogAccount: String?

    init(service: ScoutModelSelectionService? = nil) {
        self.service = service ?? ScoutModelSelectionService()
    }

    func activate(_ scope: ScoutModelSelectionScope?) {
        guard self.scope != scope else { return }
        if let previous = self.scope, writes[previous] == .rejected { writes[previous] = nil }
        visit = UUID()
        catalogRead = nil
        draftCatalogAccount = nil
        draftIntent = nil
        effort = "default"
        confirmedDisplayName = nil
        confirmed = nil
        threadRead = .idle
        catalog = .idle
        self.scope = scope
    }

    func writeStatus(for scope: ScoutModelSelectionScope?) -> Write {
        scope.flatMap { writes[$0] } ?? .idle
    }

    func allowsResponse(for scope: ScoutModelSelectionScope?) -> Bool {
        !writeStatus(for: scope).blocksResponse
    }

    func refreshThread(scope: ScoutModelSelectionScope, isCurrent: @escaping () -> Bool) async {
        guard !scope.isDraft, self.scope == scope, isCurrent(),
              writes[scope] != .pending, threadRead != .loading else { return }
        let visit = self.visit
        let current = { self.visit == visit && isCurrent() }
        threadRead = .loading
        defer {
            if self.visit == visit, threadRead == .loading { threadRead = .idle }
        }
        do {
            let snapshot = try await service.readThread(scope: scope, isCurrent: current)
            guard current(), !Task.isCancelled else { return }
            if confirmed?.binding != snapshot.binding { confirmedDisplayName = nil }
            confirmed = snapshot
            threadRead = .ready
            if let expected = writes[scope]?.requiredReadback, expected != snapshot.binding { return }
            writes[scope] = nil
        } catch {
            let issue = (error as? ScoutModelSelectionError) ?? .unavailable
            guard current(), !Task.isCancelled, issue != .changedContext else { return }
            threadRead = .failed(issue)
        }
    }

    func refreshCatalog(scope: ScoutModelSelectionScope, isCurrent: @escaping () -> Bool) async {
        guard self.scope == scope, isCurrent() else { return }
        let ticket = UUID()
        catalogRead = ticket
        let current = { self.catalogRead == ticket && isCurrent() }
        let expectedAccount = scope.isDraft ? (try? service.selectedContext().scope) : nil
        draftCatalogAccount = nil
        catalog = .loading
        defer {
            if catalogRead == ticket {
                catalogRead = nil
                if case .loading = catalog { catalog = .idle }
            }
        }
        do {
            let snapshot = try await service.choices(scope: scope, expectedAccount: expectedAccount, isCurrent: current)
            guard current(), !Task.isCancelled else { return }
            draftCatalogAccount = expectedAccount
            catalog = .loaded(snapshot)
        } catch {
            let issue = (error as? ScoutModelSelectionError) ?? .unavailable
            guard current(), !Task.isCancelled, issue != .changedContext else { return }
            catalog = .failed(issue)
        }
    }

    func effortChoice(for scope: ScoutModelSelectionScope) -> ScoutModelChoice? {
        guard scope.isPersonal, self.scope == scope, case .loaded(let snapshot) = catalog,
              let binding = draftIntent?.choice.binding ?? confirmed?.binding else { return nil }
        return snapshot.models.first { $0.binding == binding && !$0.effortLevels.isEmpty }
    }

    func setEffort(_ level: String, scope: ScoutModelSelectionScope) {
        guard let choice = effortChoice(for: scope), level == "default" || choice.effortLevels.contains(level)
        else { return }
        effort = level
    }

    func pendingEffort(scope: ScoutModelSelectionScope?) -> (ScoutModelChoice, String)? {
        guard let scope, effort != "default", let choice = effortChoice(for: scope),
              choice.effortLevels.contains(effort) else { return nil }
        return (choice, effort)
    }

    func prepareThinking(_ intent: (ScoutModelChoice, String), threadScope: ScoutModelSelectionScope,
                         messageID: Int, isCurrent: () -> Bool) async throws -> ScoutThinkingRequest {
        let (choice, level) = intent
        guard threadScope.isPersonal, messageID > 0, choice.effortLevels.contains(level), isCurrent()
        else { throw ScoutModelSelectionError.rejected }
        let saved = try await service.readThread(scope: threadScope, isCurrent: isCurrent)
        guard saved.binding == choice.binding else { throw ScoutModelSelectionError.rejected }
        if saved.inferenceMode != "think" {
            let updated = try await service.save(choice, scope: threadScope, inferenceMode: "think", isCurrent: isCurrent)
            if scope == threadScope { confirmed = updated }
        }
        return .init(provider: choice.binding.providerId, model: choice.binding.modelId,
                     thinking_effort: level, expected_message_id: messageID)
    }

    func completeWithEffort(_ intent: (ScoutModelChoice, String)?, scope: ScoutModelSelectionScope?,
                            messageID: Int?, endpoint: ScoutEndpointProfile, threadID: Int,
                            apiKey: String?, isCurrent: () -> Bool) async -> ScoutCompleteThreadResult {
        var thinking: ScoutThinkingRequest?
        if let intent {
            do {
                guard let scope, scope.threadID == threadID, let messageID else {
                    throw ScoutModelSelectionError.rejected
                }
                thinking = try await prepareThinking(intent, threadScope: scope, messageID: messageID, isCurrent: isCurrent)
            } catch {
                return .init(httpStatus: 409, taskId: nil, turnId: nil, messagesUrl: nil, traceUrl: nil,
                             acceptanceStatus: nil,
                             message: "Model or authored message could not be confirmed for thinking effort. Review the model and try again.")
            }
        }
        guard isCurrent(), !Task.isCancelled else {
            return .init(httpStatus: 409, taskId: nil, turnId: nil, messagesUrl: nil, traceUrl: nil,
                         acceptanceStatus: nil, message: "The active conversation changed.")
        }
        let result = await ScoutGuardianCompleteThreadService.complete(
            endpoint: endpoint, threadId: threadID, apiKey: apiKey, thinking: thinking, session: service.session)
        if let intent, isCurrent(), effort == intent.1, result.taskId != nil { effort = "default" }
        return result
    }

    func canSelect(_ choice: ScoutModelChoice, scope: ScoutModelSelectionScope) -> Bool {
        guard self.scope == scope, case .loaded(let snapshot) = catalog,
              snapshot.models.contains(choice) else { return false }
        if scope.isDraft {
            return draftCatalogAccount != nil && draftIntent?.choice.binding != choice.binding
        }
        let write = writeStatus(for: scope)
        return threadRead == .ready && write.allowsSelection &&
            (confirmed?.binding != choice.binding || write.blocksResponse)
    }

    func clearDraftChoice(scope: ScoutModelSelectionScope) {
        guard scope.isDraft, self.scope == scope else { return }
        draftIntent = nil
        effort = "default"
    }

    @discardableResult
    func select(_ choice: ScoutModelChoice, scope: ScoutModelSelectionScope, isCurrent: @escaping () -> Bool,
                canChange: () -> Bool) async -> Bool {
        guard isCurrent(), canChange(), canSelect(choice, scope: scope), !Task.isCancelled else { return false }
        if scope.isDraft {
            guard let account = draftCatalogAccount,
                  service.accountGeneration() == scope.accountGeneration,
                  let selected = try? service.selectedContext(), selected.scope == account,
                  ScoutConnectionIdentity(endpoint: selected.endpoint) == scope.connection else { return false }
            draftIntent = .init(scope: scope, account: account, choice: choice)
            effort = "default"
            return true
        }

        let visit = self.visit
        let current = { self.visit == visit && isCurrent() }
        let initial = writeStatus(for: scope).blocksResponse
        guard let snapshot = await writeSelection(choice, scope: scope, initial: initial, isCurrent: current),
              current() else { return false }
        confirmedDisplayName = choice.displayName
        confirmed = snapshot
        effort = "default"
        return true
    }

    func configureNewThread(_ intent: DraftIntent, scope: ScoutModelSelectionScope,
                            isCurrent: @escaping () -> Bool) async -> ScoutThreadModelSnapshot? {
        guard intent.scope.isDraft, !scope.isDraft,
              scope.connection == intent.scope.connection,
              scope.accountGeneration == intent.scope.accountGeneration,
              writes[scope] == nil else { return nil }
        guard self.scope == intent.scope, isCurrent() else {
            writes[scope] = .initialSelectionRequired(expected: intent.choice.binding)
            return nil
        }
        let visit = self.visit
        return await writeSelection(intent.choice, scope: scope, initial: true, account: intent.account,
                                    isCurrent: { self.visit == visit && isCurrent() })
    }

    func promoteDraft(from draft: ScoutModelSelectionScope, to thread: ScoutModelSelectionScope,
                      confirmed snapshot: ScoutThreadModelSnapshot?, choice: ScoutModelChoice?) {
        guard scope == draft, draft.isDraft, !thread.isDraft, draft.connection == thread.connection,
              draft.accountGeneration == thread.accountGeneration else { return }
        activate(thread)
        if let snapshot {
            confirmedDisplayName = choice?.displayName
            confirmed = snapshot
            threadRead = .ready
        }
    }

    private func writeSelection(_ choice: ScoutModelChoice, scope: ScoutModelSelectionScope,
                                initial: Bool, account: String? = nil,
                                isCurrent: () -> Bool) async -> ScoutThreadModelSnapshot? {
        let selectionRequired = Write.initialSelectionRequired(expected: choice.binding)
        writes[scope] = .pending
        do {
            let snapshot = try await service.save(choice, scope: scope, expectedAccount: account, isCurrent: isCurrent)
            guard isCurrent(), !Task.isCancelled else {
                writes[scope] = initial ? selectionRequired : .uncertain(expected: nil)
                return nil
            }
            writes[scope] = nil
            return snapshot
        } catch {
            switch error as? ScoutModelSelectionError {
            case .changedContext:
                // This scope was invalidated before the PATCH was sent.
                writes[scope] = initial ? selectionRequired : nil
            case .authenticationRequired, .denied, .rejected:
                writes[scope] = initial ? selectionRequired : (isCurrent() ? .rejected : nil)
            case .readbackRequired:
                writes[scope] = initial ? selectionRequired : .uncertain(expected: nil)
            default:
                writes[scope] = .uncertain(expected: choice.binding)
            }
            return nil
        }
    }
}
