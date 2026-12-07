import Foundation

struct ScoutDockPreferences {
    struct Selection: Equatable {
        let scope: String
        let accountGeneration: Int

        fileprivate var key: String { "scout.dock.order.v1." + scope }
    }

    struct Snapshot: Equatable {
        let selection: Selection?
        let order: [ScoutDockShortcut]
    }

    private let defaults: UserDefaults
    private let currentSelection: () -> Selection?

    init(defaults: UserDefaults = .standard, currentSelection: @escaping () -> Selection?) {
        self.defaults = defaults
        self.currentSelection = currentSelection
    }

    func load() -> Snapshot {
        let selection = currentSelection()
        let data = selection.flatMap { defaults.data(forKey: $0.key) }
        return Snapshot(selection: selection, order: Self.decodeOrder(data))
    }

    @discardableResult
    func save(_ order: [ScoutDockShortcut], from snapshot: Snapshot) -> Bool {
        guard let selection = snapshot.selection, selection == currentSelection(),
              let data = try? JSONEncoder().encode(Self.unique(order).map(\.id)) else { return false }
        defaults.set(data, forKey: selection.key)
        return true
    }

    private static func decodeOrder(_ data: Data?) -> [ScoutDockShortcut] {
        guard let data, let ids = try? JSONDecoder().decode([String].self, from: data) else {
            return ScoutDockShortcut.defaultOrder
        }
        if ids.isEmpty { return [] }
        let supported = unique(ids.compactMap(ScoutDockShortcut.init(rawValue:)))
        return supported.isEmpty ? ScoutDockShortcut.defaultOrder : supported
    }

    private static func unique(_ order: [ScoutDockShortcut]) -> [ScoutDockShortcut] {
        var seen: Set<ScoutDockShortcut> = []
        return order.filter { seen.insert($0).inserted }
    }
}
