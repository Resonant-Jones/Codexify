import AppIntents
import Foundation

struct DraftScoutMessageIntent: AppIntent {
    static let title: LocalizedStringResource = "Draft in Scout"
    static let description = IntentDescription("Open Scout with dictated or shared text ready to review in a new or existing conversation.")
    static let openAppWhenRun = true
    static let authenticationPolicy: IntentAuthenticationPolicy = .requiresLocalDeviceAuthentication

    @Parameter(title: "Message", requestValueDialog: "What would you like to capture?") var text: String
    @Parameter(title: "New Thread Project") var project: ScoutProjectEntity?
    @Parameter(title: "Existing Thread") var thread: ScoutThreadEntity?

    @MainActor
    func perform() async throws -> some IntentResult {
        let text = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { throw ScoutThreadActionError.emptyMessage }
        let target = try await ScoutThreadActions().shortcutDestination(threadID: thread?.id, projectID: project?.id)
        try Task.checkCancellation()
        ScoutShortcutRouter.shared.enqueue(.draft(text, thread: target.thread, project: target.project), scope: target.scope)
        return .result()
    }
}

struct OpenScoutThreadIntent: AppIntent {
    static let title: LocalizedStringResource = "Open Scout thread"
    static let openAppWhenRun = true
    static let authenticationPolicy: IntentAuthenticationPolicy = .requiresLocalDeviceAuthentication

    @Parameter(title: "Thread") var thread: ScoutThreadEntity

    @MainActor
    func perform() async throws -> some IntentResult {
        let target = try await ScoutThreadActions().shortcutDestination(threadID: thread.id, projectID: nil)
        guard let thread = target.thread else { throw ScoutThreadActionError.unavailableReference }
        try Task.checkCancellation()
        ScoutShortcutRouter.shared.enqueue(.thread(thread), scope: target.scope)
        return .result()
    }
}

struct OpenScoutProjectIntent: AppIntent {
    static let title: LocalizedStringResource = "Open Scout project"
    static let openAppWhenRun = true
    static let authenticationPolicy: IntentAuthenticationPolicy = .requiresLocalDeviceAuthentication

    @Parameter(title: "Project") var project: ScoutProjectEntity

    @MainActor
    func perform() async throws -> some IntentResult {
        let target = try await ScoutThreadActions().shortcutDestination(threadID: nil, projectID: project.id)
        guard let project = target.project else { throw ScoutThreadActionError.unavailableProject }
        try Task.checkCancellation()
        ScoutShortcutRouter.shared.enqueue(.project(project), scope: target.scope)
        return .result()
    }
}

struct SaveScoutFirstMessageIntent: AppIntent {
    static let title: LocalizedStringResource = "Save as a new Scout conversation"
    static let description = IntentDescription("Save text as the first message in a new conversation. Request a Guardian reply separately if you want one.")
    static let authenticationPolicy: IntentAuthenticationPolicy = .requiresLocalDeviceAuthentication

    @Parameter(title: "Message", requestValueDialog: "What would you like to capture?") var text: String
    @Parameter(title: "Project") var project: ScoutProjectEntity?

    func perform() async throws -> some IntentResult & ReturnsValue<ScoutThreadEntity> & ProvidesDialog {
        let result = try await ScoutThreadActions().saveFirstMessage(text, projectID: project?.id) { node, project in
            let dialog: IntentDialog = "Save this as the first message of a new conversation in \(project) on \(node)?"
            if #available(iOS 18.0, macOS 15.0, *) {
                try await requestConfirmation(dialog: dialog)
            } else {
                try await requestConfirmation(result: .result(dialog: dialog))
            }
        }
        return .result(value: ScoutThreadEntity(result), dialog: "Saved the first message in a new conversation on \(result.node).")
    }
}

struct SendScoutMessageIntent: AppIntent {
    static let title: LocalizedStringResource = "Send message to a Scout thread"
    static let authenticationPolicy: IntentAuthenticationPolicy = .requiresLocalDeviceAuthentication

    @Parameter(title: "Message", requestValueDialog: "What would you like to send?") var text: String
    @Parameter(title: "Thread") var thread: ScoutThreadEntity

    func perform() async throws -> some IntentResult & ReturnsValue<ScoutThreadEntity> & ProvidesDialog {
        let result = try await ScoutThreadActions().sendMessage(text, threadID: thread.id) { target in
            let dialog: IntentDialog = "Send this message to \(target.title) on \(target.node)?"
            if #available(iOS 18.0, macOS 15.0, *) {
                try await requestConfirmation(dialog: dialog)
            } else {
                try await requestConfirmation(result: .result(dialog: dialog))
            }
        }
        return .result(value: ScoutThreadEntity(result), dialog: "Message saved in \(result.title).")
    }
}

struct RequestScoutReplyIntent: AppIntent {
    static let title: LocalizedStringResource = "Request a Guardian reply"
    static let authenticationPolicy: IntentAuthenticationPolicy = .requiresLocalDeviceAuthentication

    @Parameter(title: "Thread") var thread: ScoutThreadEntity

    func perform() async throws -> some IntentResult & ReturnsValue<String> & ProvidesDialog {
        #if os(iOS) && !SWIFT_PACKAGE
        let acceptedSession = UserDefaults.standard.integer(forKey: "scout.accountSessionGeneration")
        #endif
        let task = try await ScoutThreadActions().requestReply(threadID: thread.id) { target in
            let dialog: IntentDialog = "Request a Guardian reply in \(target.title) on \(target.node)?"
            if #available(iOS 18.0, macOS 15.0, *) {
                try await requestConfirmation(dialog: dialog)
            } else {
                try await requestConfirmation(result: .result(dialog: dialog))
            }
        }
        #if os(iOS) && !SWIFT_PACKAGE
        await ScoutTaskPush.shared.follow(taskID: task, threadReference: thread.id, acceptedIn: acceptedSession)
        #endif
        return .result(value: task, dialog: "Guardian accepted the reply request.")
    }
}

struct CheckScoutReplyIntent: AppIntent {
    static let title: LocalizedStringResource = "Check a Guardian reply"
    static let description = IntentDescription("Check the latest reply in a thread or pass the task ID from Request a Guardian reply.")
    static let authenticationPolicy: IntentAuthenticationPolicy = .requiresLocalDeviceAuthentication

    @Parameter(title: "Thread") var thread: ScoutThreadEntity
    @Parameter(title: "Reply Task ID") var taskID: String?

    func perform() async throws -> some IntentResult & ProvidesDialog {
        let status = try await ScoutThreadActions().checkReply(threadID: thread.id, taskID: taskID)
        let dialog: IntentDialog
        switch status {
        case .ready: dialog = "The saved reply is ready to open in Scout."
        case .failed: dialog = "Guardian reported that the reply failed."
        case .cancelled: dialog = "The reply was cancelled."
        case .pending: dialog = "The reply is still pending."
        case .unconfirmed: dialog = "Scout couldn't confirm the reply in the recent task history. Open the conversation to check."
        case .outputUnavailable: dialog = "Guardian reported completion, but Scout couldn't read the saved reply just now."
        }
        return .result(dialog: dialog)
    }
}

struct SendScoutPhotoIntent: AppIntent {
    static let title: LocalizedStringResource = "Send a photo to Scout chat"
    static let description = IntentDescription("Use Take Photo or Select Photos as input. Save the photo in a new or existing conversation.")
    static let authenticationPolicy: IntentAuthenticationPolicy = .requiresLocalDeviceAuthentication

    @Parameter(title: "Photo") var photo: IntentFile
    @Parameter(title: "Caption") var caption: String?
    @Parameter(title: "Project for New Thread") var project: ScoutProjectEntity?
    @Parameter(title: "Existing Thread") var thread: ScoutThreadEntity?

    func perform() async throws -> some IntentResult & ReturnsValue<ScoutThreadEntity> & ProvidesDialog {
        guard thread == nil || project == nil else { throw ScoutThreadActionError.conflictingDestinations }
        let image = try ScoutChatPhoto.prepare(photo.data)
        let actions = ScoutThreadActions()
        let result: ScoutThreadReference
        if let thread {
            result = try await actions.sendMessage(caption ?? "", threadID: thread.id, photo: image) { target in
                try await confirmPhoto("Save this photo in \(target.title) on \(target.node)?")
            }
        } else {
            result = try await actions.saveFirstMessage(caption ?? "", projectID: project?.id, photo: image) { node, project in
                try await confirmPhoto("Start a new conversation with this photo in \(project) on \(node)?")
            }
        }
        return .result(value: ScoutThreadEntity(result), dialog: "Photo saved in Scout chat.")
    }

    private func confirmPhoto(_ dialog: IntentDialog) async throws {
        if #available(iOS 18.0, macOS 15.0, *) {
            try await requestConfirmation(dialog: dialog)
        } else {
            try await requestConfirmation(result: .result(dialog: dialog))
        }
    }
}
