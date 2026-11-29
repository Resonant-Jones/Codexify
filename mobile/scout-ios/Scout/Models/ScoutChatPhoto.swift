import Foundation
import CoreGraphics
import ImageIO
import UniformTypeIdentifiers

enum ScoutChatPhotoError: LocalizedError {
    case invalid, tooLarge

    var errorDescription: String? {
        switch self {
        case .invalid: return "Choose a photo or use Take Photo before this Scout action."
        case .tooLarge: return "This photo is too large for a Scout chat message."
        }
    }
}

enum ScoutChatPhoto {
    private static let prefix = "data:image/jpeg;base64,"
    private static let maxBytes = 384 * 1024

    /// Keep the upload bounded and encode pixels into a new file without the camera metadata.
    static func prepare(_ data: Data) throws -> Data {
        guard data.count <= 25 * 1024 * 1024 else { throw ScoutChatPhotoError.tooLarge }
        guard let image = thumbnail(data, maxPixels: 1_600) else { throw ScoutChatPhotoError.invalid }
        for quality in [0.80, 0.65, 0.45] {
            let output = NSMutableData()
            guard let destination = CGImageDestinationCreateWithData(output as CFMutableData,
                UTType.jpeg.identifier as CFString, 1, nil) else { throw ScoutChatPhotoError.invalid }
            CGImageDestinationAddImage(destination, image, [kCGImageDestinationLossyCompressionQuality: quality] as CFDictionary)
            guard CGImageDestinationFinalize(destination) else { throw ScoutChatPhotoError.invalid }
            if output.length <= maxBytes { return output as Data }
        }
        throw ScoutChatPhotoError.tooLarge
    }

    static func url(for jpeg: Data) -> String { prefix + jpeg.base64EncodedString() }

    static func canPreview(_ url: String) -> Bool {
        url.hasPrefix(prefix) && url.utf8.count <= prefix.utf8.count + 4 * ((maxBytes + 2) / 3)
    }

    static func thumbnail(from url: String) -> CGImage? {
        guard canPreview(url),
              let bytes = Data(base64Encoded: String(url.dropFirst(prefix.count))) else { return nil }
        return thumbnail(bytes, maxPixels: 900)
    }

    private static func thumbnail(_ data: Data, maxPixels: Int) -> CGImage? {
        guard let source = CGImageSourceCreateWithData(data as CFData, nil),
              let type = CGImageSourceGetType(source),
              UTType(type as String)?.conforms(to: .image) == true else { return nil }
        let options: [CFString: Any] = [
            kCGImageSourceShouldCache: false,
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceThumbnailMaxPixelSize: maxPixels,
        ]
        return CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary)
    }
}

enum ScoutChatSubmission: Encodable {
    case text(String)
    case photo(Data, caption: String)

    private struct TextPart: Encodable {
        let type = "text"
        let text: String
    }
    private struct ImagePart: Encodable {
        struct Source: Encodable { let url: String }
        let type = "image_url"
        let image_url: Source
    }

    func encode(to encoder: Encoder) throws {
        switch self {
        case .text(let text):
            var content = encoder.singleValueContainer()
            try content.encode(text)
        case .photo(let photo, let caption):
            var content = encoder.unkeyedContainer()
            if !caption.isEmpty { try content.encode(TextPart(text: caption)) }
            try content.encode(ImagePart(image_url: .init(url: ScoutChatPhoto.url(for: photo))))
        }
    }
}
