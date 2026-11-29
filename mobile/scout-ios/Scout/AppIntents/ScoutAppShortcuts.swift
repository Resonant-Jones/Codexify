import AppIntents

struct ScoutAppShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent: ListScoutThreadsIntent(),
            phrases: ["List threads in \(.applicationName)"],
            shortTitle: "List threads", systemImageName: "bubble.left.and.bubble.right")
        AppShortcut(intent: CreateScoutThreadIntent(),
            phrases: ["Create a thread in \(.applicationName)"],
            shortTitle: "Create thread", systemImageName: "plus.bubble")
        AppShortcut(intent: DraftScoutMessageIntent(),
            phrases: ["Draft in \(.applicationName)"], shortTitle: "Draft in Scout", systemImageName: "mic")
        AppShortcut(intent: SaveScoutFirstMessageIntent(),
            phrases: ["Save a note in \(.applicationName)"], shortTitle: "Save a note", systemImageName: "square.and.pencil")
        AppShortcut(intent: OpenScoutThreadIntent(),
            phrases: ["Open a thread in \(.applicationName)"], shortTitle: "Open thread", systemImageName: "bubble.left")
        AppShortcut(intent: OpenScoutProjectIntent(),
            phrases: ["Open a project in \(.applicationName)"], shortTitle: "Open project", systemImageName: "folder")
        AppShortcut(intent: RequestScoutReplyIntent(),
            phrases: ["Request a reply in \(.applicationName)"], shortTitle: "Request reply", systemImageName: "sparkles")
        AppShortcut(intent: CheckScoutReplyIntent(),
            phrases: ["Check a reply in \(.applicationName)"], shortTitle: "Check reply", systemImageName: "clock")
        AppShortcut(intent: FindScoutLibraryItemsIntent(),
            phrases: ["Search the library in \(.applicationName)"], shortTitle: "Search Library", systemImageName: "magnifyingglass")
        AppShortcut(intent: OpenScoutLibraryItemIntent(),
            phrases: ["Open a library item in \(.applicationName)"], shortTitle: "Open Library item", systemImageName: "books.vertical")
    }
}
