import Foundation

enum ScoutWelcome {
    static let maximumGreetingLength = 255

    struct Profile: Decodable {
        private let greetingName: String?
        let includesGreetingName: Bool

        private enum CodingKeys: String, CodingKey { case greetingName = "greeting_name" }

        init(from decoder: Decoder) throws {
            let values = try decoder.container(keyedBy: CodingKeys.self)
            includesGreetingName = values.contains(.greetingName)
            greetingName = try values.decodeIfPresent(String.self, forKey: .greetingName)
        }

        var name: String? { ScoutWelcome.normalizedGreetingName(greetingName) }
    }

    static func normalizedGreetingName(_ name: String?) -> String? {
        guard let name = name?.trimmingCharacters(in: .whitespacesAndNewlines), !name.isEmpty else { return nil }
        return name
    }

    enum ProfileError: Error, Equatable {
        case unavailable, greetingTooLong, greetingNotSingleLine, changedAccount, updateRejected, updateUnconfirmed

        var inputMessage: String? {
            switch self {
            case .greetingTooLong: return "Use up to \(ScoutWelcome.maximumGreetingLength) characters."
            case .greetingNotSingleLine: return "Use a single line for your greeting name."
            default: return nil
            }
        }
    }

    static func validateGreetingName(_ name: String?) -> ProfileError? {
        guard let name else { return nil }
        if name.utf16.count > maximumGreetingLength { return .greetingTooLong }
        if name.unicodeScalars.contains(where: {
            $0.value < 32 || $0.value == 127 || $0.value == 0x85 || $0.value == 0x2028 || $0.value == 0x2029
        }) { return .greetingNotSingleLine }
        return nil
    }

    @MainActor
    struct ProfileService {
        var session: URLSession = .scoutAuthenticated
        var selectedContext: () throws -> ScoutThreadActionContext = ScoutThreadActionContext.selected
        var accountGeneration: () -> Int = {
            UserDefaults.standard.integer(forKey: "scout.accountSessionGeneration")
        }

        func read(for context: ScoutThreadActionContext) async throws -> Profile {
            try await request(for: context)
        }

        func saveGreetingName(_ text: String?, for context: ScoutThreadActionContext) async throws -> Profile {
            try ScoutAccessOAuth.requireHosted(context.endpoint)
            let name = normalizedGreetingName(text)
            if let error = validateGreetingName(name) { throw error }
            let profile = try await request(for: context, update: GreetingUpdate(name: name))
            guard profile.includesGreetingName, profile.name == name else { throw ProfileError.updateUnconfirmed }
            return profile
        }

        private struct GreetingUpdate: Encodable {
            let name: String?

            private enum CodingKeys: String, CodingKey { case name = "greeting_name" }

            func encode(to encoder: Encoder) throws {
                var values = encoder.container(keyedBy: CodingKeys.self)
                try values.encode(name, forKey: .name)
            }
        }

        private func requireCurrent(_ context: ScoutThreadActionContext, generation: Int) throws {
            try Task.checkCancellation()
            guard accountGeneration() == generation,
                  let current = try? selectedContext(), context.isCurrent(current) else {
                throw ProfileError.changedAccount
            }
        }

        private func request(for context: ScoutThreadActionContext, update: GreetingUpdate? = nil) async throws -> Profile {
            let generation = accountGeneration()
            try requireCurrent(context, generation: generation)
            let endpoint = context.endpoint
            guard endpoint.authenticationMode == .remoteSession else { throw ProfileError.unavailable }
            let base = endpoint.baseURL.trimmingCharacters(in: .whitespacesAndNewlines)
                .trimmingCharacters(in: CharacterSet(charactersIn: "/"))
            guard let url = URL(string: base + "/api/auth/scout/profile") else { throw ProfileError.unavailable }
            var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 10)
            if let update {
                request.httpMethod = "PATCH"
                request.httpBody = try JSONEncoder().encode(update)
                request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            }
            try await ScoutRequestAuthentication.prepare(to: &request, endpoint: endpoint, apiKey: nil)
            try requireCurrent(context, generation: generation)
            let (data, response) = try await session.data(for: request)
            try requireCurrent(context, generation: generation)
            guard let http = response as? HTTPURLResponse else { throw ProfileError.unavailable }
            try ScoutRequestAuthentication.validate(response: http, endpoint: endpoint, request: request)
            guard http.statusCode == 200 else {
                if update != nil && (400..<500).contains(http.statusCode) { throw ProfileError.updateRejected }
                throw ProfileError.unavailable
            }
            return try JSONDecoder().decode(Profile.self, from: data)
        }
    }

    struct Visits: Codable {
        private(set) var latest: Date?
        private(set) var previous: Date?

        mutating func record(_ now: Date, calendar: Calendar) {
            if let latest, calendar.isDate(latest, inSameDayAs: now) { return }
            if let latest, latest.timeIntervalSince(now) <= 0 {
                previous = latest
            } else {
                previous = nil
            }
            latest = now
        }
    }

    static func greeting(name: String?, previousVisit: Date?, now: Date = Date(),
                         timeZone: TimeZone = .current, region: String? = Locale.current.region?.identifier) -> String {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = timeZone
        let address = name.map { ", \($0)" } ?? ""
        let date = calendar.dateComponents([.month, .day, .weekday, .weekdayOrdinal], from: now)
        if date.month == 1, date.day == 1 { return "Happy New Year\(address)!" }
        if region == "US", date.month == 11, date.weekday == 5, date.weekdayOrdinal == 4 {
            return "Happy Thanksgiving\(address)!"
        }
        if let previousVisit {
            let days = calendar.dateComponents([.day], from: calendar.startOfDay(for: previousVisit),
                                               to: calendar.startOfDay(for: now)).day ?? 0
            if (0...1).contains(days) {
                let greetings = ["Let’s get back to work\(address)!", "Ask me a question\(address)!",
                                 "What are we working on today\(address)?", "What’s on your mind\(address)?"]
                let day = calendar.ordinality(of: .day, in: .era, for: now) ?? 0
                return greetings[day % greetings.count]
            }
            if days >= 7 { return "It’s been a minute\(address)." }
        }
        return "Welcome back\(address)!"
    }
}
