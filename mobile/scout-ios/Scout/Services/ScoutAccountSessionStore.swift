import Foundation
import CryptoKit
import Security

struct ScoutAccountSession: Codable {
    let token: String
    let userID: String
    let expiresAt: Date
    let profileID: UUID
    let origin: String

    func validate(for profile: ScoutEndpointProfile, now: Date = Date()) throws {
        guard profileID == profile.id, origin == (try ScoutAccessOAuth.origin(for: profile)) else {
            throw ScoutRequestAuthenticationError.wrongConnection
        }
        guard !token.isEmpty, !userID.isEmpty,
              token.allSatisfy({ $0.isASCII && $0.asciiValue! >= 33 && $0.asciiValue! <= 126 }) else {
            throw ScoutRequestAuthenticationError.invalidSession
        }
        guard expiresAt > now else { throw ScoutRequestAuthenticationError.expiredSession }
    }
}

struct ScoutAccountSessionStore {
    // Compare-and-delete must serialize with saves across every store instance.
    private static let lock = NSRecursiveLock()
    private let service = "ai.resonantconstructs.codexify.scout.account-session"

    // Each Air profile has one atomic keychain value with sessions indexed by
    // canonical account ID and one explicit selection.
    private struct AirAccounts: Codable {
        var selected: String?
        var sessions: [String: ScoutAccountSession] = [:]
    }

    struct AirPersistence {
        let read: (String) throws -> Data?
        let write: (String, Data) throws -> Void
    }

    private let airPersistence: AirPersistence?
    private let defaults: UserDefaults

    init(airPersistence: AirPersistence? = nil, defaults: UserDefaults = .standard) {
        self.airPersistence = airPersistence
        self.defaults = defaults
    }

    private func invalidateClientViews() {
        let key = "scout.accountSessionGeneration"
        defaults.set(defaults.integer(forKey: key) + 1, forKey: key)
    }

    private func accountKey(_ profile: ScoutEndpointProfile) throws -> String {
        guard profile.authenticationMode == .remoteSession,
              !ScoutAirAccountConfiguration.isAir(profile) || ScoutAccessOAuth.isRootEndpoint(profile) else {
            throw ScoutRequestAuthenticationError.wrongConnection
        }
        let scope = profile.id.uuidString + "|" + (try ScoutAccessOAuth.origin(for: profile))
        return ScoutAccessOAuth.base64URL(Data(SHA256.hash(data: Data(scope.utf8))))
    }

    private func query(_ profile: ScoutEndpointProfile) throws -> [String: Any] {
        let isAir = ScoutAirAccountConfiguration.isAir(profile)
        return [kSecClass as String: kSecClassGenericPassword,
                kSecAttrService as String: isAir ? service + ".air" : service,
                kSecAttrAccount as String: try accountKey(profile)]
    }

    func save(_ session: ScoutAccountSession, for profile: ScoutEndpointProfile) throws {
        Self.lock.lock(); defer { Self.lock.unlock() }
        try session.validate(for: profile)
        if ScoutAirAccountConfiguration.isAir(profile) {
            var accounts = try readAirAccounts(profile)
            accounts.sessions[session.userID] = session
            accounts.selected = session.userID
            try writeAirAccounts(accounts, profile: profile)
        } else {
            try writeData(JSONEncoder().encode(session), match: query(profile))
            invalidateClientViews()
        }
    }

    private func writeData(_ data: Data, match: [String: Any]) throws {
        let status = SecItemUpdate(match as CFDictionary, [kSecValueData as String: data] as CFDictionary)
        if status == errSecSuccess { return }
        guard status == errSecItemNotFound else { throw ScoutKeychainError.saveFailed(status: status) }
        var insert = match
        insert[kSecValueData as String] = data
        insert[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        insert[kSecAttrSynchronizable as String] = false
        let added = SecItemAdd(insert as CFDictionary, nil)
        guard added == errSecSuccess else { throw ScoutKeychainError.saveFailed(status: added) }
    }

    func load(for profile: ScoutEndpointProfile) throws -> ScoutAccountSession? {
        Self.lock.lock(); defer { Self.lock.unlock() }
        if ScoutAirAccountConfiguration.isAir(profile) {
            let accounts = try readAirAccounts(profile)
            return accounts.selected.flatMap { accounts.sessions[$0] }
        }
        guard let data = try readData(match: query(profile)) else { return nil }
        return try JSONDecoder().decode(ScoutAccountSession.self, from: data)
    }

    private func readData(match query: [String: Any]) throws -> Data? {
        var match = query
        match[kSecReturnData as String] = true
        match[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: AnyObject?
        let status = SecItemCopyMatching(match as CFDictionary, &result)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess, let data = result as? Data else { throw ScoutKeychainError.loadFailed(status: status) }
        return data
    }

    private func readAirAccounts(_ profile: ScoutEndpointProfile) throws -> AirAccounts {
        guard ScoutAirAccountConfiguration.isAir(profile) else { throw ScoutRequestAuthenticationError.wrongConnection }
        let match = try query(profile)
        let data: Data?
        if let airPersistence {
            data = try airPersistence.read(accountKey(profile))
        } else {
            data = try readData(match: match)
        }
        guard let data else { return AirAccounts() }
        return try JSONDecoder().decode(AirAccounts.self, from: data)
    }

    private func writeAirAccounts(_ accounts: AirAccounts, profile: ScoutEndpointProfile) throws {
        let match = try query(profile)
        let data = try JSONEncoder().encode(accounts)
        if let airPersistence {
            try airPersistence.write(accountKey(profile), data)
        } else {
            try writeData(data, match: match)
        }
        invalidateClientViews()
    }

    func airAccountIDs(for profile: ScoutEndpointProfile) throws -> [String] {
        Self.lock.lock(); defer { Self.lock.unlock() }
        return try readAirAccounts(profile).sessions.values
            .filter { (try? $0.validate(for: profile)) != nil }.map(\.userID).sorted()
    }

    func selectAirAccount(_ id: String, for profile: ScoutEndpointProfile) throws {
        Self.lock.lock(); defer { Self.lock.unlock() }
        var accounts = try readAirAccounts(profile)
        guard let account = accounts.sessions[id] else { throw ScoutRequestAuthenticationError.sessionRequired }
        try account.validate(for: profile)
        guard accounts.selected != id else { return }
        accounts.selected = id
        try writeAirAccounts(accounts, profile: profile)
    }

    @discardableResult
    func delete(for profile: ScoutEndpointProfile, ifMatching token: String) throws -> Bool {
        try Self.deleteIfMatching(token, load: { try load(for: profile) }, remove: { try delete(for: profile) })
    }

    // Injected storage keeps race regressions independent of the host Keychain.
    @discardableResult
    static func deleteIfMatching(_ token: String, load: () throws -> ScoutAccountSession?,
                                 remove: () throws -> Void) throws -> Bool {
        lock.lock(); defer { lock.unlock() }
        guard !token.isEmpty, try load()?.token == token else { return false }
        try remove()
        return true
    }

    func delete(for profile: ScoutEndpointProfile) throws {
        Self.lock.lock(); defer { Self.lock.unlock() }
        if ScoutAirAccountConfiguration.isAir(profile) {
            var accounts = try readAirAccounts(profile)
            guard let selected = accounts.selected else { return }
            accounts.sessions.removeValue(forKey: selected)
            accounts.selected = nil
            try writeAirAccounts(accounts, profile: profile)
            return
        }
        let status = SecItemDelete(try query(profile) as CFDictionary)
        guard status == errSecSuccess || status == errSecItemNotFound else { throw ScoutKeychainError.deleteFailed(status: status) }
        if status == errSecSuccess { invalidateClientViews() }
    }
}

extension URLSession {
    static let scoutAuthenticated: URLSession = {
        let config = URLSessionConfiguration.ephemeral
        config.httpShouldSetCookies = false
        config.httpCookieStorage = nil
        config.urlCredentialStorage = nil
        config.requestCachePolicy = .reloadIgnoringLocalCacheData
        return URLSession(configuration: config, delegate: ScoutAuthNoRedirect(), delegateQueue: nil)
    }()
}
