import Foundation

struct ScoutChatMessageSummary: Codable, Equatable {
    let id: Int?
    let role: String?
    let content: String?
    let created_at: String?
    let updated_at: String?
    var photoURL: String? = nil

    private enum CodingKeys: String, CodingKey {
        case id, role, content, created_at, updated_at, metadata
    }

    private struct PhotoMetadata: Codable {
        struct Part: Codable {
            struct Source: Codable { let url: String }
            let type: String
            let image_url: Source?
        }
        let original_content: [Part]
    }
}

struct ScoutChatMessagesResponse: Codable, Equatable {
    let ok: Bool?
    let total: Int?
    let messages: [ScoutChatMessageSummary]?
}

extension ScoutChatMessageSummary {
    init(from decoder: Decoder) throws {
        let value = try decoder.container(keyedBy: CodingKeys.self)
        id = try value.decodeIfPresent(Int.self, forKey: .id)
        role = try value.decodeIfPresent(String.self, forKey: .role)
        content = try value.decodeIfPresent(String.self, forKey: .content)
        created_at = try value.decodeIfPresent(String.self, forKey: .created_at)
        updated_at = try value.decodeIfPresent(String.self, forKey: .updated_at)
        if role == "user", let metadata = try? value.decode(PhotoMetadata.self, forKey: .metadata) {
            photoURL = metadata.original_content.first {
                $0.type == "image_url" && $0.image_url.map { ScoutChatPhoto.canPreview($0.url) } == true
            }?.image_url?.url
        }
    }

    func encode(to encoder: Encoder) throws {
        var value = encoder.container(keyedBy: CodingKeys.self)
        try value.encodeIfPresent(id, forKey: .id)
        try value.encodeIfPresent(role, forKey: .role)
        try value.encodeIfPresent(content, forKey: .content)
        try value.encodeIfPresent(created_at, forKey: .created_at)
        try value.encodeIfPresent(updated_at, forKey: .updated_at)
        if let photoURL {
            let metadata = PhotoMetadata(original_content: [.init(type: "image_url", image_url: .init(url: photoURL))])
            try value.encode(metadata, forKey: .metadata)
        }
    }
}
