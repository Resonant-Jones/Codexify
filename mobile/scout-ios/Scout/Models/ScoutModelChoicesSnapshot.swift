import Foundation

struct ScoutModelBinding: Encodable, Hashable {
    let providerId: String
    let modelId: String

    func hash(into hasher: inout Hasher) {
        hasher.combine(providerId)
        hasher.combine(modelId)
    }

    static func == (lhs: Self, rhs: Self) -> Bool {
        lhs.providerId.utf8.elementsEqual(rhs.providerId.utf8) &&
            lhs.modelId.utf8.elementsEqual(rhs.modelId.utf8)
    }
}

struct ScoutModelChoice: Equatable, Identifiable {
    let binding: ScoutModelBinding
    let displayName: String
    var effortLevels: [String] = []
    var providerDisplayName: String? = nil

    var id: String { binding.modelId }
}

struct ScoutModelProviderGroup: Identifiable, Equatable {
    let id: String
    let name: String
    var models: [ScoutModelChoice]
}

/// Guardian's scoped model projection. Each row needs affirmative text-chat evidence.
struct ScoutModelChoicesSnapshot: Decodable, Equatable {
    enum InventoryState: String, Decodable { case available, unavailable }

    let inventoryState: InventoryState
    let models: [ScoutModelChoice]

    var providerGroups: [ScoutModelProviderGroup] {
        var groups: [ScoutModelProviderGroup] = []
        for model in models {
            let id = model.binding.providerId
            if let index = groups.firstIndex(where: { $0.id == id }) {
                groups[index].models.append(model)
            } else {
                groups.append(.init(id: id, name: model.providerDisplayName ?? (id == "local" ? "Local models" : id),
                                    models: [model]))
            }
        }
        return groups
    }

    init(personal catalog: ScoutLLMCatalogSnapshot) {
        var choices: [ScoutModelChoice] = []
        let order = ["low", "medium", "high", "xhigh", "max"]
        for provider in catalog.providers ?? [] {
            guard provider.enabled == true, provider.available == true,
                  let providerID = provider.id, !providerID.isEmpty else { continue }
            let name = provider.displayName?.trimmingCharacters(in: .whitespacesAndNewlines)
            let providerName = name?.isEmpty == false ? name : nil
            for model in provider.models ?? [] {
                guard model.supports_chat == true, model.supports_text_input == true,
                      model.selectable != false, model.available != false,
                      let id = model.id, !id.isEmpty, !choices.contains(where: { $0.binding == .init(providerId: providerID, modelId: id) }) else { continue }
                let levels = model.thinking_effort?.requires_mode == "think" ? model.thinking_effort?.levels ?? [] : []
                choices.append(.init(binding: .init(providerId: providerID, modelId: id),
                                     displayName: model.displayName ?? id,
                                     effortLevels: order.filter { levels.contains($0) },
                                     providerDisplayName: providerName))
            }
        }
        inventoryState = .available
        models = choices
    }

    private enum CodingKeys: String, CodingKey {
        case inventoryState = "inventory_state"
        case providers
    }

    private struct Provider: Decodable {
        struct Model: Decodable {
            let id: String
            let displayName: String
            let supports_chat: Bool
            let supports_text_input: Bool
        }
        let id: String
        let models: [Model]
    }

    init(from decoder: Decoder) throws {
        let values = try decoder.container(keyedBy: CodingKeys.self)
        let state = try values.decode(InventoryState.self, forKey: .inventoryState)
        let providers = try values.decode([Provider].self, forKey: .providers)
        let rows = providers.flatMap(\.models)
        guard providers.count <= 1, providers.allSatisfy({ $0.id == "local" }),
              state == .available || rows.isEmpty,
              Set(rows.map(\.id)).count == rows.count,
              rows.allSatisfy({ model in
                  model.supports_chat && model.supports_text_input && !model.id.isEmpty &&
                      model.id == model.id.trimmingCharacters(in: .whitespacesAndNewlines) &&
                      !model.displayName.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
              }) else {
            throw DecodingError.dataCorruptedError(forKey: .providers, in: values,
                debugDescription: "Invalid account model choices.")
        }
        inventoryState = state
        models = rows.map { model in
            .init(binding: .init(providerId: "local", modelId: model.id), displayName: model.displayName)
        }
    }
}
