import ActivityKit
import Combine
import Foundation
import Security
import UIKit
import UserNotifications

@MainActor
final class ScoutTaskPush: ObservableObject {
    static let shared = ScoutTaskPush()

    private struct Watch: Codable, Identifiable {
        let id: UUID
        let generation: UUID
        let scope: String
        let sessionGeneration: Int
        let taskID: String
        let threadID: Int
        let expiresAt: Date
    }

    private struct Retired: Codable {
        let generation: UUID
        let scope: String
        let expiresAt: Date
    }

    private struct Registration: Encodable, Equatable {
        let generation: UUID
        let watch_id: UUID
        let task_id: String
        let thread_id: Int
        let alert_token: String?
        let activity_token: String?
    }

    private struct OptOut: Encodable { let generation: UUID }
    private let defaults = UserDefaults.standard
    private let lifetime: TimeInterval = 8 * 60 * 60
    private static let appKey = "scout.push.generation"
    private static let recordsKey = "scout.push.watches"
    private static let retiredKey = "scout.push.retired"
    private static let tokenService = "ai.resonantconstructs.codexify.scout.apns"

    @Published private(set) var enabled: Bool
    @Published private(set) var message: String?
    @Published private(set) var changing = false
    private var activityObservers: [UUID: Task<Void, Never>] = [:]
    private var currentActivityTokens: [UUID: Data] = [:]
    private var pending: Set<UUID> = []
    private var publishing: Set<UUID> = []
    private var authorizedAlerts = false
    private var published: [UUID: Registration] = [:]
    private var queuedOpen: UUID?

    private init() {
        enabled = UserDefaults.standard.string(forKey: Self.appKey) != nil
    }

    private var generation: UUID? {
        defaults.string(forKey: Self.appKey).flatMap(UUID.init(uuidString:))
    }

    private var sessionGeneration: Int {
        defaults.integer(forKey: "scout.accountSessionGeneration")
    }

    private var knownWatches: [Watch] {
        get {
            (defaults.data(forKey: Self.recordsKey)
                .flatMap { try? JSONDecoder().decode([Watch].self, from: $0) } ?? [])
                .filter { $0.expiresAt > Date() && $0.sessionGeneration == sessionGeneration }
        }
        set { defaults.set(try? JSONEncoder().encode(newValue), forKey: Self.recordsKey) }
    }

    private var retired: [Retired] {
        get {
            (defaults.data(forKey: Self.retiredKey)
                .flatMap { try? JSONDecoder().decode([Retired].self, from: $0) } ?? [])
                .filter { $0.expiresAt > Date() }
        }
        set { defaults.set(try? JSONEncoder().encode(newValue), forKey: Self.retiredKey) }
    }

    func setEnabled(_ enabled: Bool) async {
        guard !changing, enabled != self.enabled else { return }
        changing = true
        defer { changing = false }
        message = nil

        if enabled {
            guard let context = hostedContext() else {
                message = "Sign in to Hosted Codexify to use Guardian task updates."
                return
            }
            let notifications = UNUserNotificationCenter.current()
            do {
                authorizedAlerts = try await notifications.requestAuthorization(options: [.alert, .sound])
            } catch {
                authorizedAlerts = false
            }
            guard let current = hostedContext(), context.isCurrent(current) else { return }
            defaults.set(UUID().uuidString, forKey: Self.appKey)
            self.enabled = true
            if authorizedAlerts {
                UIApplication.shared.registerForRemoteNotifications()
                message = "Scout will follow new Guardian replies."
            } else {
                message = "Enable notifications in iOS Settings for reply alerts. Live Activities can still appear."
            }
        } else if let generation {
            self.enabled = false
            defaults.removeObject(forKey: Self.appKey)
            for scope in Set(knownWatches.filter { $0.generation == generation }.map(\.scope)) {
                retired.append(.init(generation: generation, scope: scope, expiresAt: Date().addingTimeInterval(lifetime)))
            }
            for activity in Activity<ScoutTaskActivity>.activities {
                await activity.end(nil, dismissalPolicy: .immediate)
            }
            await syncRetired()
        }
    }

    func applicationReady() async {
        let activeWatches = knownWatches
        knownWatches = activeWatches
        let activeIDs = Set(activeWatches.map(\.id))
        for id in Set(activityObservers.keys).subtracting(activeIDs) {
            activityObservers.removeValue(forKey: id)?.cancel()
            currentActivityTokens.removeValue(forKey: id)
            published.removeValue(forKey: id)
        }
        if let id = queuedOpen {
            queuedOpen = nil
            await open(id)
        }
        if enabled {
            let settings = await UNUserNotificationCenter.current().notificationSettings()
            authorizedAlerts = [.authorized, .provisional, .ephemeral].contains(settings.authorizationStatus)
            if authorizedAlerts { UIApplication.shared.registerForRemoteNotifications() }
        }
        await syncRetired()
        if let context = hostedContext(), let generation {
            let watches = knownWatches.filter { $0.scope == context.scope && $0.generation == generation }
            for activity in Activity<ScoutTaskActivity>.activities {
                if let watch = watches.first(where: { $0.id == activity.attributes.watchID }) {
                    observe(activity, watch: watch)
                } else {
                    await activity.end(nil, dismissalPolicy: .immediate)
                }
            }
            for watch in watches.suffix(8).reversed() { await publish(watch) }
        } else {
            for activity in Activity<ScoutTaskActivity>.activities {
                await activity.end(nil, dismissalPolicy: .immediate)
            }
        }
    }

    func receiveDeviceToken(_ token: Data) async {
        storeDeviceToken(token)
        guard enabled, let context = hostedContext(), let generation else { return }
        for watch in knownWatches where watch.scope == context.scope && watch.generation == generation {
            await publish(watch)
        }
    }

    func reportRegistrationFailure() {
        message = "iOS couldn't register Scout for push. Check signing and notification settings."
    }

    func follow(taskID: String, threadReference: String, acceptedIn acceptedSession: Int) async {
        guard enabled, sessionGeneration == acceptedSession,
              let generation, let context = hostedContext(),
              let threadID = context.threadID(for: threadReference) else { return }
        let watch: Watch
        if let existing = knownWatches.first(where: {
            $0.scope == context.scope && $0.taskID == taskID && $0.generation == generation
        }) {
            watch = existing
        } else {
            watch = Watch(id: UUID(), generation: generation, scope: context.scope,
                          sessionGeneration: acceptedSession, taskID: taskID, threadID: threadID,
                          expiresAt: Date().addingTimeInterval(lifetime))
            knownWatches = Array(knownWatches.suffix(63)) + [watch]
        }

        if UIApplication.shared.applicationState == .active && ActivityAuthorizationInfo().areActivitiesEnabled,
           !Activity<ScoutTaskActivity>.activities.contains(where: { $0.attributes.watchID == watch.id }) {
            do {
                let activity = try Activity.request(
                    attributes: ScoutTaskActivity(watchID: watch.id),
                    content: .init(state: .init(phase: .waiting), staleDate: Date().addingTimeInterval(180)),
                    pushType: .token
                )
                observe(activity, watch: watch)
            } catch {
                message = "Scout couldn't start a Live Activity for this reply."
            }
        }
        let settings = await UNUserNotificationCenter.current().notificationSettings()
        authorizedAlerts = [.authorized, .provisional, .ephemeral].contains(settings.authorizationStatus)
        await publish(watch)
    }

    private func observe(_ activity: Activity<ScoutTaskActivity>, watch: Watch) {
        if let current = activity.pushToken { currentActivityTokens[watch.id] = current }
        guard activityObservers[watch.id] == nil else { return }
        activityObservers[watch.id] = Task {
            for await token in activity.pushTokenUpdates {
                guard !Task.isCancelled else { return }
                currentActivityTokens[watch.id] = token
                await publish(watch)
            }
        }
    }

    private func publish(_ watch: Watch) async {
        guard publishing.insert(watch.id).inserted else {
            pending.insert(watch.id)
            return
        }
        defer { publishing.remove(watch.id) }

        repeat {
            pending.remove(watch.id)
            guard enabled, generation == watch.generation, sessionGeneration == watch.sessionGeneration,
                  watch.expiresAt > Date(),
                  let context = hostedContext(), context.scope == watch.scope else { return }
            let alerts = authorizedAlerts ? deviceToken().map(hex) : nil
            let liveActivity = currentActivityTokens[watch.id].map(hex)
            guard alerts != nil || liveActivity != nil else { return }
            let registration = Registration(
                generation: watch.generation, watch_id: watch.id, task_id: watch.taskID, thread_id: watch.threadID,
                alert_token: alerts, activity_token: liveActivity
            )
            if published[watch.id] == registration { continue }
            let accepted = await request(method: "PUT", value: registration, context: context,
                                         generation: watch.generation, acceptedIn: watch.sessionGeneration)
            if accepted {
                published[watch.id] = registration
            } else if generation == watch.generation {
                message = "Guardian couldn't register task updates for this reply."
            }
        } while pending.contains(watch.id)
    }

    private func syncRetired() async {
        guard let context = hostedContext() else { return }
        for item in retired where item.scope == context.scope {
            if await request(method: "DELETE", value: OptOut(generation: item.generation), context: context) {
                retired = retired.filter { $0.generation != item.generation || $0.scope != item.scope }
            } else {
                message = "Scout couldn't confirm that Guardian stopped existing alerts. It will retry when you reopen Scout."
            }
        }
    }

    private func request<T: Encodable>(method: String, value: T, context: ScoutThreadActionContext,
                                       generation requested: UUID? = nil, acceptedIn acceptedSession: Int? = nil) async -> Bool {
        let profile = context.endpoint
        let base = profile.baseURL.trimmingCharacters(in: .whitespacesAndNewlines)
            .trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        guard let url = URL(string: base + "/api/auth/scout/push-watches"),
              let account = try? ScoutAccountSessionStore().load(for: profile) else { return false }
        var request = URLRequest(url: url, timeoutInterval: 5)
        request.httpMethod = method
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        do {
            request.httpBody = try JSONEncoder().encode(value)
            try await ScoutRequestAuthentication.prepare(to: &request, endpoint: profile, apiKey: nil, accountSession: account)
            guard !Task.isCancelled, let current = hostedContext(), context.isCurrent(current),
                  requested == nil || requested == generation,
                  acceptedSession == nil || acceptedSession == sessionGeneration else { return false }
            let (_, response) = try await URLSession.scoutAuthenticated.data(for: request)
            guard let response = response as? HTTPURLResponse else { return false }
            try ScoutRequestAuthentication.validate(response: response, endpoint: profile, request: request)
            guard let selected = hostedContext(), context.isCurrent(selected),
                  acceptedSession == nil || acceptedSession == sessionGeneration else { return false }
            return response.statusCode == 204
        } catch { return false }
    }

    func handleURL(_ url: URL) async {
        guard url.scheme == "codexify-scout", url.host == "task-watch",
              url.pathComponents.count == 2, let id = UUID(uuidString: url.lastPathComponent) else { return }
        await open(id)
    }

    func open(_ id: UUID) async {
        guard let watch = knownWatches.first(where: { $0.id == id }) else { return }
        guard let context = hostedContext() else {
            queuedOpen = id
            return
        }
        guard context.scope == watch.scope else { return }
        let reference = context.reference(id: watch.threadID, title: nil)
        guard let destination = try? await ScoutThreadActions().shortcutDestination(threadID: reference.id, projectID: nil),
              let thread = destination.thread, let current = hostedContext(), context.isCurrent(current),
              watch.sessionGeneration == sessionGeneration else { return }
        ScoutShortcutRouter.shared.enqueue(.task(thread, taskID: watch.taskID), scope: destination.scope)
    }

    private func hostedContext() -> ScoutThreadActionContext? {
        guard let context = try? ScoutThreadActionContext.selected(),
              context.endpoint.authenticationMode == .remoteSession,
              (try? ScoutAccessOAuth.requireHosted(context.endpoint)) != nil else { return nil }
        return context
    }

    private func hex(_ data: Data) -> String { data.map { String(format: "%02x", $0) }.joined() }

    private var tokenQuery: [String: Any] {
        [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: Self.tokenService,
         kSecAttrAccount as String: "device"]
    }

    private func storeDeviceToken(_ token: Data) {
        let value = [kSecValueData as String: token]
        if SecItemUpdate(tokenQuery as CFDictionary, value as CFDictionary) == errSecItemNotFound {
            var item = tokenQuery
            item[kSecValueData as String] = token
            item[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
            SecItemAdd(item as CFDictionary, nil)
        }
    }

    private func deviceToken() -> Data? {
        var query = tokenQuery
        query[kSecReturnData as String] = true
        var result: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &result) == errSecSuccess else { return nil }
        return result as? Data
    }
}

final class ScoutPushAppDelegate: NSObject, UIApplicationDelegate, UNUserNotificationCenterDelegate {
    func application(_ application: UIApplication,
                     didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]? = nil) -> Bool {
        UNUserNotificationCenter.current().delegate = self
        return true
    }

    func application(_ application: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data) {
        Task { @MainActor in await ScoutTaskPush.shared.receiveDeviceToken(deviceToken) }
    }

    func application(_ application: UIApplication, didFailToRegisterForRemoteNotificationsWithError error: Error) {
        Task { @MainActor in ScoutTaskPush.shared.reportRegistrationFailure() }
    }

    func userNotificationCenter(_ center: UNUserNotificationCenter,
                                didReceive response: UNNotificationResponse) async {
        let data = response.notification.request.content.userInfo
        if let value = data["watch_id"] as? String, let id = UUID(uuidString: value) {
            await ScoutTaskPush.shared.open(id)
        }
    }

    func userNotificationCenter(_ center: UNUserNotificationCenter,
                                willPresent notification: UNNotification) async -> UNNotificationPresentationOptions {
        [.banner, .list, .sound]
    }
}
