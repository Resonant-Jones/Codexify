import Foundation

enum ScoutTranscriptFormat {
    static let maximumFormattedBytes = 64 * 1024

    struct ImagePart: Equatable {
        var text: String
        var imageID: String? = nil
        var imageURL: String? = nil
    }

    /// Message source remains untouched. Only non-code image references become media.
    static func imageParts(_ source: String, archived: Bool = false) -> [ImagePart] {
        guard source.utf8.count <= maximumFormattedBytes else { return [.init(text: source)] }
        let pattern = #"<!--\s*cfy-media:image:(?:(?:generated|uploaded):)?([0-9a-fA-F-]{36})\s*-->|!\[([^\]\n]*)\]\(([^\s\)]+)\)"#
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return [.init(text: source)] }
        var parts: [ImagePart] = []
        var prose = ""
        var fence: Character?
        var fenceLength = 0
        for line in source.split(separator: "\n", omittingEmptySubsequences: false) {
            let trimmed = line.drop(while: { $0 == " " })
            if let first = trimmed.first, first == "`" || first == "~" {
                let count = trimmed.prefix(while: { $0 == first }).count
                if count >= 3 {
                    if fence == nil { fence = first; fenceLength = count }
                    else if fence == first && count >= fenceLength { fence = nil }
                    prose += String(line) + "\n"
                    continue
                }
            }
            guard fence == nil, !line.contains("`") else { prose += String(line) + "\n"; continue }
            let text = String(line)
            var cursor = text.startIndex
            let wholeLine = NSRange(text.startIndex..., in: text)
            let markerRanges = archived ? archivedMarker.matches(in: text, range: wholeLine).map(\.range) : []
            for match in regex.matches(in: text, range: wholeLine) {
                guard !markerRanges.contains(where: { NSIntersectionRange($0, match.range).length > 0 }),
                      let range = Range(match.range, in: text) else { continue }
                // Inline code is evidence, not a media request.
                let prefix = text[..<range.lowerBound]
                guard prefix.filter({ $0 == "`" }).count % 2 == 0 else { continue }
                let id = Range(match.range(at: 1), in: text).map { String(text[$0]) }
                if let id, UUID(uuidString: id) == nil { continue }
                prose += text[cursor..<range.lowerBound]
                if !prose.isEmpty { parts.append(.init(text: prose)); prose = "" }
                let url = Range(match.range(at: 3), in: text).map { String(text[$0]) }
                let alt = Range(match.range(at: 2), in: text).map { String(text[$0]) } ?? "Image"
                parts.append(.init(text: alt.isEmpty ? "Image" : alt, imageID: id, imageURL: url))
                cursor = range.upperBound
            }
            prose += text[cursor...] + "\n"
        }
        if !prose.isEmpty { parts.append(.init(text: prose)) }
        guard parts.contains(where: { $0.imageID != nil || $0.imageURL != nil }) else { return [.init(text: source)] }
        return parts
    }

    enum Block {
        case prose(AttributedString, heading: Int?, quote: Bool, marker: String?, depth: Int)
        case code(String, language: String?)
        case table([[AttributedString]])
        case divider
    }

    private static let archivedMarker = try! NSRegularExpression(
        pattern: #"\uE200(image_group|entity)\uE202([^\uE200\uE201\r\n]{1,8000})\uE201"#)

    private static func archivedDisplay(kind: String, payload: String) -> String? {
        guard let json = try? JSONSerialization.jsonObject(with: Data(payload.utf8)) else { return nil }
        if kind == "entity" {
            guard let fields = json as? [Any], (2...3).contains(fields.count),
                  let category = fields[0] as? String,
                  category.range(of: "^[a-z_]{1,40}$", options: .regularExpression) != nil,
                  let label = fields[1] as? String else { return nil }
            let trimmed = label.trimmingCharacters(in: .whitespacesAndNewlines)
            return trimmed.isEmpty ? nil : String(trimmed.prefix(260))
        }
        guard let fields = json as? [String: Any], fields["layout"] as? String == "carousel",
              let queries = fields["query"] as? [Any] else { return nil }
        let terms = queries.prefix(12).compactMap { query -> String? in
            guard let term = (query as? String)?.trimmingCharacters(in: .whitespacesAndNewlines),
                  !term.isEmpty else { return nil }
            return String(term.prefix(200))
        }
        let label = "Archived image search (original images not in this marker)"
        return terms.isEmpty ? label : label + ": " + terms.joined(separator: " • ")
    }

    static func markdown(_ source: String, archived: Bool = false) -> [Block]? {
        guard source.utf8.count <= maximumFormattedBytes else { return nil }
        // Protect the archive JSON during Markdown parsing. Expand only to display text,
        // and restore the exact marker in code or a link label. Never replay a search.
        var input = source
        var markers: [(token: String, original: String, label: String)] = []
        if archived, source.contains("\u{E200}") {
            let prefix = "\u{E210}\(UUID().uuidString.replacingOccurrences(of: "-", with: "")):"
            for match in archivedMarker.matches(in: source, range: NSRange(source.startIndex..., in: source)).reversed() {
                guard let range = Range(match.range, in: source),
                      let kind = Range(match.range(at: 1), in: source),
                      let payload = Range(match.range(at: 2), in: source),
                      let label = archivedDisplay(kind: String(source[kind]), payload: String(source[payload]))
                else { continue }
                let token = "\(prefix)\(markers.count)\u{E211}"
                markers.append((token, String(source[range]), label))
                input.replaceSubrange(range, with: token)
            }
        }
        guard let parsed = try? AttributedString(markdown: input, options: .init(interpretedSyntax: .full))
        else { return nil }

        typealias Component = PresentationIntent.IntentType
        var groups: [(intents: [Component], text: AttributedString)] = []
        for run in parsed.runs {
            let intents = run.presentationIntent?.components ?? []
            var text = AttributedString(parsed[run.range])
            let isCode = intents.contains { intent in
                if case .codeBlock = intent.kind { return true }
                return false
            }
            let literal = isCode || run.inlinePresentationIntent?.contains(.code) == true
            let original = String(text.characters)
            var visible = literal ? original : normalizeArrows(original)
            for marker in markers {
                visible = visible.replacingOccurrences(of: marker.token,
                    with: literal || text.link != nil ? marker.original : marker.label)
            }
            if visible != original {
                text = AttributedString(visible, attributes: run.attributes)
            }
            if let url = text.link, !["https", "http", "mailto"].contains(url.scheme?.lowercased() ?? "") {
                text.link = nil
            }
            text.imageURL = nil
            if groups.last?.intents == intents {
                groups[groups.count - 1].text += text
            } else {
                groups.append((intents, text))
            }
        }

        var blocks: [Block] = []
        var table: [[AttributedString]] = []
        var tableID: Int?
        var renderedListItems: Set<Int> = []
        for (intents, text) in groups {
            let tableIntent = intents.first { intent in
                if case .table = intent.kind { return true }
                return false
            }
            if let parent = tableIntent, case .table(let columns) = parent.kind,
               let cell = intents.first, case .tableCell(let column) = cell.kind,
               intents.count >= 3 {
                if tableID != parent.identity {
                    if !table.isEmpty { blocks.append(.table(table)) }
                    table = []
                    tableID = parent.identity
                }
                let row: Int
                switch intents[1].kind {
                case .tableHeaderRow: row = 0
                case .tableRow(let index): row = index
                default: continue
                }
                guard columns.count > 0, columns.count <= 16,
                      row >= 0, row < 200 / columns.count,
                      column >= 0, column < columns.count else { return nil }
                while table.count <= row {
                    table.append(Array(repeating: AttributedString(), count: columns.count))
                }
                table[row][column] = text
                continue
            }

            if !table.isEmpty {
                blocks.append(.table(table))
                table = []
                tableID = nil
            }

            switch intents.first?.kind {
            case .thematicBreak:
                blocks.append(.divider)
            case .codeBlock(let language):
                blocks.append(.code(String(text.characters), language: language))
            default:
                var heading: Int?
                var quote = false
                var depth = 0
                var marker: String?
                var item: Component?
                for intent in intents {
                    switch intent.kind {
                    case .header(let level): heading = level
                    case .blockQuote: quote = true
                    case .listItem: if item == nil { item = intent }
                    case .orderedList, .unorderedList:
                        depth += 1
                        if depth == 1, let item, case .listItem(let number) = item.kind,
                           renderedListItems.insert(item.identity).inserted {
                            if case .orderedList = intent.kind { marker = "\(number)." }
                            else { marker = "•" }
                        }
                    default: break
                    }
                }
                blocks.append(.prose(text, heading: heading, quote: quote, marker: marker, depth: depth))
            }
        }
        if !table.isEmpty { blocks.append(.table(table)) }
        return blocks
    }

    // Match the Web chat's simple arrow notation in prose and leave code alone.
    private static func normalizeArrows(_ text: String) -> String {
        guard text.contains("\\") else { return text }
        let arrows = [("leftrightarrow", "↔"), ("rightarrow", "→"), ("leftarrow", "←"), ("to", "→")]
        return arrows.reduce(text) { value, arrow in
            let command = #"\\"# + arrow.0
            return value.replacingOccurrences(of: #"\$\s*"# + command + #"\s*\$"#,
                with: arrow.1, options: .regularExpression)
                .replacingOccurrences(of: command + #"\b"#, with: arrow.1, options: .regularExpression)
        }
    }

    /// Preview UTF-8 sequences misdecoded as Latin-1 or Windows-1252. The
    /// user chooses whether to view the candidate; the stored source is untouched.
    static func repairedEncodingPreview(_ source: String) -> String? {
        guard source.utf8.count <= maximumFormattedBytes else { return nil }
        let scalars = Array(source.unicodeScalars)
        var output = String.UnicodeScalarView()
        var index = 0
        while index < scalars.count {
            let scalar = scalars[index]
            let width: Int
            switch scalar.value {
            case 0xC2...0xDF: width = 2
            case 0xE0...0xEF: width = 3
            case 0xF0...0xF4: width = 4
            default: width = 0
            }
            if width > 0, index + width <= scalars.count {
                let bytes = scalars[index..<(index + width)].compactMap(legacyByte)
                if bytes.count == width, let decoded = String(bytes: bytes, encoding: .utf8),
                   let recovered = decoded.unicodeScalars.first, !CharacterSet.controlCharacters.contains(recovered) {
                    output.append(recovered)
                    index += width
                    continue
                }
            }
            output.append(scalar)
            index += 1
        }
        let repaired = String(output)
        return repaired == source ? nil : repaired
    }

    private static func legacyByte(_ scalar: Unicode.Scalar) -> UInt8? {
        if let byte = UInt8(exactly: scalar.value) { return byte }
        return windows1252[scalar]
    }

    private static let windows1252: [Unicode.Scalar: UInt8] = [
        "€": 0x80, "‚": 0x82, "ƒ": 0x83, "„": 0x84, "…": 0x85, "†": 0x86, "‡": 0x87,
        "ˆ": 0x88, "‰": 0x89, "Š": 0x8A, "‹": 0x8B, "Œ": 0x8C, "Ž": 0x8E,
        "‘": 0x91, "’": 0x92, "“": 0x93, "”": 0x94, "•": 0x95, "–": 0x96, "—": 0x97,
        "˜": 0x98, "™": 0x99, "š": 0x9A, "›": 0x9B, "œ": 0x9C, "ž": 0x9E, "Ÿ": 0x9F
    ]
}
