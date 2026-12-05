import Foundation

struct ScoutChatMessageSummary: Codable, Equatable {
    let id: Int?
    let role: String?
    let content: String?
    let created_at: String?
    let updated_at: String?
    let metadata: Metadata?

    struct Metadata: Codable, Equatable { let origin: String? }

    init(id: Int?, role: String?, content: String?, created_at: String?, updated_at: String?, metadata: Metadata? = nil) {
        self.id = id
        self.role = role
        self.content = content
        self.created_at = created_at
        self.updated_at = updated_at
        self.metadata = metadata
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.init(id: try c.decodeIfPresent(Int.self, forKey: .id),
                  role: try c.decodeIfPresent(String.self, forKey: .role),
                  content: try c.decodeIfPresent(String.self, forKey: .content),
                  created_at: try c.decodeIfPresent(String.self, forKey: .created_at),
                  updated_at: try c.decodeIfPresent(String.self, forKey: .updated_at),
                  metadata: try? c.decodeIfPresent(Metadata.self, forKey: .metadata))
    }

    var displaysArchivedMarkers: Bool { role == "assistant" && metadata?.origin == "chatgpt_import" }
}

struct ScoutChatMessagesResponse: Codable, Equatable {
    let ok: Bool?
    let total: Int?
    let messages: [ScoutChatMessageSummary]?
}
