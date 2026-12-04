import Foundation

struct ScoutLibraryReference: Identifiable {
    enum Item {
        case resource(ScoutLibraryResource)
        case widget(ScoutSavedWidget)
    }

    let scope: String
    let node: String
    let item: Item

    var id: String {
        switch item {
        case .resource(let resource): return "library.v1.\(scope).resource.\(resource.id)"
        case .widget(let widget): return "library.v1.\(scope).widget.\(widget.id)"
        }
    }

    var title: String {
        switch item {
        case .resource(let resource): return resource.title
        case .widget(let widget): return widget.name
        }
    }

    var symbol: String {
        switch item {
        case .resource(let resource): return resource.isImage ? "photo" : "doc"
        case .widget: return "square.stack.3d.up"
        }
    }
}

struct ScoutLibraryActions {
    var threads = ScoutThreadActions()
    private let pageLimit = 3

    struct SearchResult {
        let matches: [ScoutLibraryReference]
        let isPartial: Bool
    }

    func find(_ text: String) async throws -> SearchResult {
        let query = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !query.isEmpty else { return .init(matches: [], isPartial: false) }
        return try await scan { $0.title.localizedCaseInsensitiveContains(query) }
    }

    func resolve(_ ids: [String]) async throws -> [ScoutLibraryReference] {
        guard !ids.isEmpty else { return [] }
        let context = try threads.current()
        guard ids.allSatisfy({ $0.hasPrefix("library.v1.\(context.scope).") }) else {
            throw ScoutThreadActionError.unavailableLibraryItem
        }
        let ids = Set(ids)
        let result = try await scan(context: context, stopAfter: ids.count) { ids.contains($0.id) }
        if result.isPartial && result.matches.count < ids.count { throw ScoutThreadActionError.incompleteLibrary }
        return result.matches
    }

    private func scan(context: ScoutThreadActionContext? = nil, stopAfter: Int? = nil,
                      matches: (ScoutLibraryReference) -> Bool) async throws -> SearchResult {
        let context = try context ?? threads.current()
        let service = context.library(session: threads.session)
        var results: [ScoutLibraryReference] = []
        var seen: Set<String> = []
        var isPartial = false

        func append(_ items: [ScoutLibraryReference.Item]) {
            for item in items {
                let reference = ScoutLibraryReference(scope: context.scope, node: context.endpoint.name, item: item)
                if matches(reference), seen.insert(reference.id).inserted { results.append(reference) }
            }
        }

        for source in ScoutLibraryFilter.all.sources {
            var offset = 0
            for page in 0..<pageLimit {
                try Task.checkCancellation()
                try threads.requireCurrent(context)
                let result = await service.fetch(source, offset: offset)
                try threads.requireCurrent(context)
                append(result.resources.map(ScoutLibraryReference.Item.resource))
                if stopAfter == results.count { return .init(matches: results, isPartial: isPartial) }
                isPartial = isPartial || result.issue != nil ||
                    (result.coverage == .bounded && (result.nextOffset == nil || page == pageLimit - 1))
                guard let next = result.nextOffset, next > offset else { break }
                offset = next
            }
        }

        let widgets = ScoutSavedWidgets(transport: service)
        var offset = 0
        for page in 0..<pageLimit {
            try Task.checkCancellation()
            try threads.requireCurrent(context)
            let result: ScoutSavedWidgetPage
            do {
                result = try await widgets.list(offset: offset)
            } catch {
                try Task.checkCancellation()
                try threads.requireCurrent(context)
                isPartial = true
                break
            }
            try threads.requireCurrent(context)
            append(result.widgets.map(ScoutLibraryReference.Item.widget))
            if stopAfter == results.count { break }
            guard let next = result.next_offset, next > offset else { break }
            isPartial = isPartial || page == pageLimit - 1
            offset = next
        }
        return .init(matches: results, isPartial: isPartial)
    }
}
