import Foundation

/// The identifiers are an inseparable pair. Display labels never enter a request.
struct ScoutModelSelection: Hashable, Codable {
    let providerId: String
    let modelId: String

    var label: String { "\(providerId) · \(modelId)" }

    var isConcrete: Bool {
        [providerId, modelId].allSatisfy {
            !$0.isEmpty && $0 == $0.trimmingCharacters(in: .whitespacesAndNewlines)
                && $0.lowercased() != "default"
        }
    }
}

struct ScoutCatalogModel: Codable, Equatable {
    struct ReleasePosture: Codable, Equatable {
        let release_supported: Bool?
        let proof_required: Bool?
    }

    let id: String?
    let displayName: String?
    let supports_chat: Bool?
    let supports_vision: Bool?
    let model_kind: String?
    let supports_text_input: Bool?
    let release_supported: Bool?
    let release_posture: ReleasePosture?
    let profile_id: String?
    let profile_source: String?
    let display_vendor: String?

    fileprivate var selectable: Bool {
        guard supports_chat == true, supports_text_input != false,
              model_kind == nil || model_kind == "chat" || model_kind == "vision_chat" else { return false }
        // As in WebUI's isChatSelectableModel, Whoosh'd inventory can be
        // selectable without constituting a release qualification.
        if let profile_id, !profile_id.isEmpty,
           profile_source == "whooshd_model_profile" || display_vendor == "Whoosh'd" { return true }
        return release_supported != false && release_posture?.release_supported != false
            && release_posture?.proof_required != true
    }
}

struct ScoutCatalogProvider: Codable, Equatable {
    struct Truth: Codable, Equatable {
        let selectable: Bool?
        let authorized: Bool?
        let supported_profile_approved: Bool?
    }

    let id: String?
    let displayName: String?
    let enabled: Bool?
    let available: Bool?
    let authorized: Bool?
    let truth: Truth?
    let models: [ScoutCatalogModel]?
}

struct ScoutLLMCatalogSnapshot: Codable, Equatable {
    let providers: [ScoutCatalogProvider]?

    struct Choice: Identifiable, Equatable {
        let id: ScoutModelSelection
        let title: String
    }

    var choices: [Choice] {
        var seen = Set<ScoutModelSelection>()
        var result = [Choice]()
        for provider in providers ?? [] {
            guard let providerID = provider.id, provider.enabled == true, provider.available == true,
                  provider.authorized == true, provider.truth?.authorized != false,
                  provider.truth?.selectable != false, provider.truth?.supported_profile_approved != false else { continue }
            for model in provider.models ?? [] where model.selectable {
                guard let modelID = model.id else { continue }
                let pair = ScoutModelSelection(providerId: providerID, modelId: modelID)
                guard pair.isConcrete, seen.insert(pair).inserted else { continue }
                result.append(Choice(id: pair, title: model.displayName ?? modelID))
            }
        }
        return result
    }
}
