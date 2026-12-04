import AppIntents
import Foundation

struct ScoutProjectEntity: AppEntity {
    let id: String
    let name: String
    let node: String

    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Scout project"
    static let defaultQuery = ScoutProjectEntityQuery()

    init(_ reference: ScoutProjectReference) {
        id = reference.id
        name = reference.project.name
        node = reference.node
    }

    var displayRepresentation: DisplayRepresentation {
        DisplayRepresentation(title: "\(name)", subtitle: "\(node)", image: .init(systemName: "folder"))
    }
}

struct ScoutProjectEntityQuery: EntityStringQuery {
    func entities(for identifiers: [ScoutProjectEntity.ID]) async throws -> [ScoutProjectEntity] {
        let matches = try await ScoutThreadActions().resolveProjects(identifiers)
        return matches.map(ScoutProjectEntity.init)
    }

    func entities(matching string: String) async throws -> [ScoutProjectEntity] {
        let query = string.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !query.isEmpty else { return [] }
        return try await ScoutThreadActions().projects()
            .filter { $0.project.name.localizedCaseInsensitiveContains(query) }
            .map(ScoutProjectEntity.init)
    }

    func suggestedEntities() async throws -> [ScoutProjectEntity] { [] }
}
