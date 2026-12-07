// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "Scout",
    platforms: [.macOS(.v13)],
    products: [
        .library(name: "Scout", targets: ["Scout"]),
    ],
    targets: [
        .target(
            name: "Scout",
            path: "Scout",
            exclude: [
                "Views/",
                "Models/ScoutTaskActivity.swift",
                "Services/ScoutTaskPush.swift",
                "Resources/",
                "ScoutApp.swift",
                "ContentView.swift",
            ],
            sources: [
                "Models/ScoutAppRoute.swift",
                "Models/ScoutDockShortcut.swift",
                "Models/ScoutPushWatch.swift",
                "Models/ScoutSidebarGesture.swift",
                "Models/ScoutEndpointProfile.swift",
                "Models/ScoutHealthSnapshot.swift",
                "Models/ScoutLLMHealthSnapshot.swift",
                "Models/ScoutLLMCatalogSnapshot.swift",
                "Models/ScoutChatThreadSummary.swift",
                "Models/ScoutChatMessageSummary.swift",
                "Models/ScoutChatPhoto.swift",
                "Services/ScoutConversationState.swift",
                "Services/ScoutDockPreferences.swift",
                "Services/ScoutComposerFlow.swift",
                "Services/ScoutGenerativeUI.swift",
                "Services/ScoutOpenUI.swift",
                "Services/ScoutSandboxWidget.swift",
                "Services/ScoutTranscriptFormat.swift",
                "Services/ScoutThreadActions.swift",
                "Services/ScoutShortcutRouter.swift",
                "Services/ScoutLibraryActions.swift",
                "AppIntents/Intents/ScoutLibraryIntents.swift",
                "AppIntents/Entities/ScoutThreadEntity.swift",
                "AppIntents/Entities/ScoutProjectEntity.swift",
                "AppIntents/Intents/ScoutConversationIntents.swift",
                "AppIntents/Queries/ScoutThreadEntityQuery.swift",
                "AppIntents/Intents/ListScoutThreadsIntent.swift",
                "AppIntents/Intents/CreateScoutThreadIntent.swift",
                "AppIntents/ScoutAppShortcuts.swift",
                "Models/ScoutThreadDocumentSummary.swift",
                "Models/ScoutDocumentDetail.swift",
                "Models/ScoutRAGTraceSnapshot.swift",
                "Models/ScoutTaskReceiptSummary.swift",
                "Services/ScoutEndpointConnectivityProbe.swift",
                "Services/ScoutRequestAuthentication.swift",
                "Services/ScoutLLMHealthProbe.swift",
                "Services/ScoutLLMCatalogProbe.swift",
                "Services/ScoutGuardianThreadsProbe.swift",
                "Services/ScoutProjectsService.swift",
                "Services/ScoutGuardianThreadMessagesProbe.swift",
                "Services/ScoutGuardianSendMessageService.swift",
                "Services/ScoutGuardianCompleteThreadService.swift",
                "Services/ScoutTaskEventStreamService.swift",
                "Services/ScoutThreadDocumentsProbe.swift",
                "Services/ScoutDocumentDetailProbe.swift",
                "Services/ScoutDocumentReader.swift",
                "Services/ScoutRAGTraceProbe.swift",
                "Services/ScoutThreadTasksProbe.swift",
                "Services/ScoutMediaDocumentsProbe.swift",
                "Services/ScoutLibraryService.swift",
                "Services/ScoutSavedWidgets.swift",
                "Services/ScoutCreateThreadProbe.swift",
                "Services/ScoutRenameThreadProbe.swift",
                "Services/ScoutKeychainStore.swift",
                "Services/ScoutAccessOAuth.swift",
                "Services/ScoutAccessCredentialStore.swift",
                "Services/ScoutIngressRenewal.swift",
                "Services/ScoutAccessSignIn.swift",
                "Services/ScoutIngressQualification.swift",
                "Services/ScoutAccountSessionStore.swift",
                "Services/ScoutAccountHandoff.swift",
                "Services/ScoutAuthenticationQualification.swift",
            ],
            linkerSettings: [
                .linkedFramework("Security")
            ]
        ),
        .testTarget(
            name: "ScoutTests",
            dependencies: ["Scout"],
            path: "Tests/ScoutTests"
        ),
    ]
)

// SwiftPM tests run through the ScoutTests XCTest target. The standalone test
// runner remains available, and the iOS app itself lives in CodexifyScout.xcodeproj.
//
// Build the library:
//   cd mobile/scout-ios && swift build
//
// Run tests:
//   swiftc -o /tmp/scout_test_runner \
//     Scout/Models/*.swift \
//     Scout/Services/*.swift \
//     Tests/Runner.swift \
//     -framework Security \
//     && /tmp/scout_test_runner
