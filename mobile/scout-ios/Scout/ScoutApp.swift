import SwiftUI

@main
struct ScoutApp: App {
    @UIApplicationDelegateAdaptor(ScoutPushAppDelegate.self) private var pushDelegate
    @Environment(\.scenePhase) private var scenePhase
    @AppStorage("scout.activeEndpointProfile") private var profileData: Data = Data()
    @AppStorage("scout.accountSessionGeneration") private var sessionGeneration = 0

    var body: some Scene {
        WindowGroup {
            ContentView()
                .task(id: profileData) { await ScoutTaskPush.shared.applicationReady() }
                .onChange(of: sessionGeneration) { _, _ in
                    Task { await ScoutTaskPush.shared.applicationReady() }
                }
                .onChange(of: scenePhase) { _, phase in
                    if phase == .active { Task { await ScoutTaskPush.shared.applicationReady() } }
                }
                .onOpenURL { url in Task { await ScoutTaskPush.shared.handleURL(url) } }
        }
    }
}
