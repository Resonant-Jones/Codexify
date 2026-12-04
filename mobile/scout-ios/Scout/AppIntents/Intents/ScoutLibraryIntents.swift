import AppIntents

struct ScoutLibraryEntity: AppEntity {
    let id: String
    let title: String
    let node: String
    let symbol: String

    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Scout Library item"
    static let defaultQuery = ScoutLibraryEntityQuery()

    init(_ reference: ScoutLibraryReference) {
        id = reference.id
        title = reference.title
        node = reference.node
        symbol = reference.symbol
    }

    var displayRepresentation: DisplayRepresentation {
        DisplayRepresentation(title: "\(title)", subtitle: "\(node)", image: .init(systemName: symbol))
    }
}

struct ScoutLibraryEntityQuery: EntityStringQuery {
    func entities(for identifiers: [ScoutLibraryEntity.ID]) async throws -> [ScoutLibraryEntity] {
        try await ScoutLibraryActions().resolve(identifiers).map(ScoutLibraryEntity.init)
    }

    func entities(matching string: String) async throws -> [ScoutLibraryEntity] {
        let result = try await ScoutLibraryActions().find(string)
        if result.matches.isEmpty && result.isPartial { throw ScoutThreadActionError.incompleteLibrary }
        return result.matches.map(ScoutLibraryEntity.init)
    }

    func suggestedEntities() async throws -> [ScoutLibraryEntity] { [] }
}

struct FindScoutLibraryItemsIntent: AppIntent {
    static let title: LocalizedStringResource = "Find in Scout Library"
    static let authenticationPolicy: IntentAuthenticationPolicy = .requiresLocalDeviceAuthentication

    @Parameter(title: "Search", requestValueDialog: "What should I look for in your Library?") var query: String

    func perform() async throws -> some IntentResult & ReturnsValue<[ScoutLibraryEntity]> & ProvidesDialog {
        let result = try await ScoutLibraryActions().find(query)
        let count = result.matches.count
        let dialog: IntentDialog = result.isPartial
            ? "Found \(count) matches in the pages Scout could read. There may be more."
            : "Found \(count) Library matches."
        return .result(value: result.matches.map(ScoutLibraryEntity.init), dialog: dialog)
    }
}

struct OpenScoutLibraryItemIntent: AppIntent {
    static let title: LocalizedStringResource = "Open Scout Library item"
    static let openAppWhenRun = true
    static let authenticationPolicy: IntentAuthenticationPolicy = .requiresLocalDeviceAuthentication

    @Parameter(title: "Library Item") var item: ScoutLibraryEntity

    @MainActor
    func perform() async throws -> some IntentResult {
        guard let reference = try await ScoutLibraryActions().resolve([item.id]).first else {
            throw ScoutThreadActionError.unavailableLibraryItem
        }
        try Task.checkCancellation()
        ScoutShortcutRouter.shared.enqueue(.library(reference), scope: reference.scope)
        return .result()
    }
}
