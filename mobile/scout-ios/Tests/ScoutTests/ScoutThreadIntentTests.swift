import Foundation
import AppIntents
import XCTest
@testable import Scout

private final class ThreadIntentURLProtocol: URLProtocol {
    static var requests: [URLRequest] = []
    static var status = 200
    static var body = #"{"threads":[{"id":7,"title":"Existing"}],"has_more":false}"#
    static var onRequest: (() -> Void)?
    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func startLoading() {
        Self.requests.append(request)
        Self.onRequest?()
        client?.urlProtocol(self, didReceive: HTTPURLResponse(url: request.url!, statusCode: Self.status,
            httpVersion: nil, headerFields: nil)!, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data(Self.body.utf8))
        client?.urlProtocolDidFinishLoading(self)
    }
    override func stopLoading() {}
}

final class ScoutThreadIntentTests: XCTestCase {
    private var session: URLSession!
    override func setUp() {
        super.setUp()
        ThreadIntentURLProtocol.requests = []
        ThreadIntentURLProtocol.status = 200
        ThreadIntentURLProtocol.body = #"{"threads":[{"id":7,"title":"Existing"}],"has_more":false}"#
        ThreadIntentURLProtocol.onRequest = nil
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [ThreadIntentURLProtocol.self]
        session = URLSession(configuration: config)
    }
    override func tearDown() {
        session.invalidateAndCancel()
        ThreadIntentURLProtocol.onRequest = nil
        super.tearDown()
    }

    private func profile(_ url: String = "https://personal.example/vault", id: UUID = UUID(),
                         mode: ScoutEndpointAuthenticationMode = .localAPIKey) -> ScoutEndpointProfile {
        ScoutEndpointProfile(id: id, name: "Personal Vault", baseURL: url, transportType: .tailscale,
            authenticationState: .unconfigured, validationState: .unconfigured, lastConnectedAt: nil, authenticationMode: mode)
    }
    private func context(_ p: ScoutEndpointProfile? = nil, key: String = "fixture-operator") throws -> ScoutThreadActionContext {
        try ScoutThreadActionContext(endpoint: p ?? profile(), apiKey: key)
    }
    private func remote(_ p: ScoutEndpointProfile, user: String, token: String = "fixture-account") throws -> ScoutThreadActionContext {
        try ScoutThreadActionContext(endpoint: p, accountSession: ScoutAccountSession(token: token, userID: user,
            expiresAt: Date().addingTimeInterval(3600), profileID: p.id, origin: ScoutAccessOAuth.origin(for: p)))
    }
    private func actions(_ context: ScoutThreadActionContext) -> ScoutThreadActions {
        ScoutThreadActions(current: { context }, session: session)
    }

    func testActualReadIntentAndQueryUseProtectedExistingService() async throws {
        let selected = try context()
        let result = try await ListScoutThreadsIntent().perform(using: actions(selected))
        let entities = try XCTUnwrap(result.value)
        XCTAssertEqual(entities.map(\.id), [selected.reference(id: 7, title: nil).id])
        XCTAssertEqual(entities.first?.title, "Existing")
        let resolved = try await ScoutThreadEntityQuery().entities(for: entities.map(\.id), using: actions(selected))
        XCTAssertEqual(resolved.first?.title, "Existing")
        XCTAssertEqual(ThreadIntentURLProtocol.requests.count, 2)
        for request in ThreadIntentURLProtocol.requests {
            XCTAssertEqual(request.httpMethod, "GET")
            XCTAssertEqual(request.url?.absoluteString, "https://personal.example/vault/api/chat/threads")
            XCTAssertEqual(request.value(forHTTPHeaderField: "X-API-Key"), "fixture-operator")
            XCTAssertNil(request.value(forHTTPHeaderField: "Authorization"))
        }
        let suggestions = try await ScoutThreadEntityQuery().suggestedEntities()
        XCTAssertTrue(suggestions.isEmpty)
        XCTAssertEqual(ThreadIntentURLProtocol.requests.count, 2)
    }

    func testCreateIntentConfirmsBeforeExistingServiceAndReturnsCanonicalID() async throws {
        let selected = try context()
        ThreadIntentURLProtocol.body = #"{"id":12,"thread":{"id":12,"title":"Canonical"}}"#
        let intent = CreateScoutThreadIntent()
        intent.threadTitle = "  New thread  "
        var confirmed = false
        let result = try await intent.perform(using: actions(selected)) { captured, title in
            XCTAssertTrue(ThreadIntentURLProtocol.requests.isEmpty)
            XCTAssertEqual(captured.scope, selected.scope)
            XCTAssertEqual(title, "New thread")
            confirmed = true
        }
        XCTAssertTrue(confirmed)
        XCTAssertEqual(result.value?.id, selected.reference(id: 12, title: nil).id)
        XCTAssertEqual(result.value?.title, "Canonical")
        let request = try XCTUnwrap(ThreadIntentURLProtocol.requests.first)
        XCTAssertEqual(request.httpMethod, "POST")
        XCTAssertEqual(request.url?.path, "/vault/api/chat/threads")
        // URLProtocol supplies body streams on some Foundation versions; consume only fixture bytes.
        var data = request.httpBody
        if data == nil, let stream = request.httpBodyStream {
            stream.open(); defer { stream.close() }
            var buffer = [UInt8](repeating: 0, count: 1024)
            let count = stream.read(&buffer, maxLength: buffer.count)
            if count > 0 { data = Data(buffer.prefix(count)) }
        }
        let body = try XCTUnwrap(data)
        XCTAssertEqual(try JSONSerialization.jsonObject(with: body) as? [String: String], ["title": "New thread"])
        XCTAssertEqual(ThreadIntentURLProtocol.requests.count, 1) // No send/completion/retry.
    }

    func testScopeIncludesProfileNodeBasePathModeAndAccountButNeverCredentials() throws {
        let p = profile()
        let selected = try context(p)
        XCTAssertEqual(selected.scope, try context(p, key: "replacement-fixture-key").scope)
        XCTAssertFalse(selected.reference(id: 7, title: nil).id.contains("fixture-operator"))
        for different in [profile(p.baseURL), profile("https://other.example/vault", id: p.id),
                          profile("https://personal.example/other", id: p.id)] {
            XCTAssertNotEqual(selected.scope, try context(different).scope)
        }
        let pRemote = profile(p.baseURL, id: p.id, mode: .remoteSession)
        let a = try remote(pRemote, user: "account-a")
        XCTAssertNotEqual(a.scope, selected.scope)
        XCTAssertNotEqual(a.scope, try remote(pRemote, user: "account-b").scope)
        XCTAssertEqual(a.scope, try remote(pRemote, user: "account-a", token: "replacement-account").scope)
        XCTAssertFalse(a.isCurrent(try remote(pRemote, user: "account-a", token: "replacement-account")))
        XCTAssertEqual(selected.scope, try context(profile("https://PERSONAL.example:443/vault/", id: p.id)).scope)
    }

    func testDockPreferencesKeepAccountsAndConnectionsIsolated() throws {
        let suiteName = "ScoutThreadIntentTests.dock." + UUID().uuidString
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suiteName))
        defer { defaults.removePersistentDomain(forName: suiteName) }

        let endpoint = profile(mode: .remoteSession)
        var selected = try remote(endpoint, user: "account-a")
        let preferences = ScoutDockPreferences(defaults: defaults) {
            .init(scope: selected.scope, accountGeneration: 1)
        }
        XCTAssertTrue(preferences.save([.projects], from: preferences.load()))

        selected = try remote(endpoint, user: "account-b")
        XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)
        XCTAssertTrue(preferences.save([.library], from: preferences.load()))

        for other in [profile(endpoint.baseURL, mode: .remoteSession),
                      profile("https://other.example/vault", id: endpoint.id, mode: .remoteSession),
                      profile("https://personal.example/other", id: endpoint.id, mode: .remoteSession)] {
            selected = try remote(other, user: "account-a")
            XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)
        }

        let local = profile(endpoint.baseURL, id: endpoint.id)
        selected = try context(local)
        XCTAssertEqual(preferences.load().order, ScoutDockShortcut.defaultOrder)
        XCTAssertTrue(preferences.save([], from: preferences.load()))
        selected = try context(local, key: "replacement-fixture-key")
        XCTAssertEqual(preferences.load().order, [])

        selected = try remote(endpoint, user: "account-a", token: "replacement-account")
        XCTAssertEqual(preferences.load().order, [.projects])
        selected = try remote(endpoint, user: "account-b")
        XCTAssertEqual(preferences.load().order, [.library])
    }

    func testWrongScopeAndMalformedReferenceFailBeforeDispatch() async throws {
        let selected = try context()
        for id in [try context().reference(id: 7, title: nil).id, selected.reference(id: 0, title: nil).id,
                   selected.reference(id: 7, title: nil).id + "garbage"] {
            do { _ = try await actions(selected).resolve([id]); XCTFail("Unexpected resolution") }
            catch { XCTAssertEqual(error as? ScoutThreadActionError, .unavailableReference) }
        }
        XCTAssertTrue(ThreadIntentURLProtocol.requests.isEmpty)
    }

    func testDeletedThreadIsNotResolvedFromCachedTitleAndPartialPageIsExplicit() async throws {
        let selected = try context()
        let id = selected.reference(id: 99, title: "Cached title").id
        let missing = try await actions(selected).resolve([id])
        XCTAssertTrue(missing.isEmpty)
        ThreadIntentURLProtocol.body = #"{"threads":[],"has_more":true}"#
        do { _ = try await actions(selected).resolve([id]); XCTFail("Partial catalog reported missing") }
        catch { XCTAssertEqual(error as? ScoutThreadActionError, .incompleteCatalog) }
    }

    func testCancelledConfirmationAndChangedProfileDoNotWrite() async throws {
        var selected = try context()
        let service = ScoutThreadActions(current: { selected }, session: session)
        do {
            _ = try await service.create(title: "New") { _, _ in throw CancellationError() }
            XCTFail("Cancelled confirmation wrote")
        } catch { XCTAssertTrue(error is CancellationError) }
        do {
            _ = try await service.create(title: "New") { _, _ in selected = try self.context() }
            XCTFail("Changed profile wrote")
        } catch { XCTAssertEqual(error as? ScoutThreadActionError, .changedConnection) }
        XCTAssertTrue(ThreadIntentURLProtocol.requests.isEmpty)
    }

    func testDelayedReadOrWriteCannotPublishUnderChangedProfile() async throws {
        for write in [false, true] {
            var selected = try context()
            let service = ScoutThreadActions(current: { selected }, session: session)
            ThreadIntentURLProtocol.body = write ? #"{"id":12}"# : #"{"threads":[],"has_more":false}"#
            ThreadIntentURLProtocol.onRequest = { selected = try! self.context() }
            do {
                if write { _ = try await service.create(title: "New") { _, _ in } }
                else { _ = try await service.list() }
                XCTFail("Stale result published")
            } catch { XCTAssertEqual(error as? ScoutThreadActionError, .changedConnection) }
        }
        XCTAssertEqual(ThreadIntentURLProtocol.requests.count, 2)
    }

    func testRemoteReadPinsCanonicalSessionAndNeverFallsBackToKey() async throws {
        let p = profile(mode: .remoteSession)
        let selected = try remote(p, user: "fixture-user")
        _ = try await actions(selected).list()
        let request = try XCTUnwrap(ThreadIntentURLProtocol.requests.first)
        XCTAssertEqual(request.value(forHTTPHeaderField: "Authorization"), "Bearer fixture-account")
        XCTAssertNil(request.value(forHTTPHeaderField: "X-API-Key"))
        XCTAssertThrowsError(try ScoutThreadActionContext(endpoint: p, apiKey: "fixture-key"))
    }

    func testInvalidReadAndUncertainWritesNeverProduceEntitiesOrRetry() async throws {
        let selected = try context()
        ThreadIntentURLProtocol.body = #"{"threads":[{"id":7},{"id":7}]}"#
        do { _ = try await actions(selected).list(); XCTFail("Duplicate identities accepted") }
        catch { XCTAssertEqual(error as? ScoutThreadActionError, .invalidResponse) }
        for body in ["{}", #"{"id":0}"#, #"{"id":7,"thread":{"id":8}}"#] {
            ThreadIntentURLProtocol.body = body
            do { _ = try await actions(selected).create(title: "New") { _, _ in }; XCTFail("Unconfirmed write claimed") }
            catch { XCTAssertEqual(error as? ScoutThreadActionError, .uncertainWrite) }
        }
        ThreadIntentURLProtocol.status = 503
        do { _ = try await actions(selected).create(title: "New") { _, _ in }; XCTFail("Failed write claimed") }
        catch { XCTAssertEqual(error as? ScoutThreadActionError, .uncertainWrite) }
        XCTAssertEqual(ThreadIntentURLProtocol.requests.count, 5)
    }

    func testAcceptedWriteAndLostAuthenticationCannotClaimCreation() async throws {
        let selected = try context()
        ThreadIntentURLProtocol.status = 202
        ThreadIntentURLProtocol.body = #"{"id":12}"#
        do { _ = try await actions(selected).create(title: "New") { _, _ in }; XCTFail("Acceptance labeled creation") }
        catch { XCTAssertEqual(error as? ScoutThreadActionError, .uncertainWrite) }
        var authorized = true
        let service = ScoutThreadActions(current: {
            guard authorized else { throw ScoutThreadActionError.authenticationRequired }
            return selected
        }, session: session)
        do {
            _ = try await service.create(title: "New") { _, _ in authorized = false }
            XCTFail("Credential loss wrote")
        } catch { XCTAssertEqual(error as? ScoutThreadActionError, .changedConnection) }
        XCTAssertEqual(ThreadIntentURLProtocol.requests.count, 1)
    }

    func testFirstMessageUsesSelectedProjectAndDoesNotRequestReply() async throws {
        let selected = try context()
        let service = actions(selected)
        let projectID = "project.v1.\(selected.scope).42"
        let projects = #"[{"id":42,"name":"Field notes"}]"#
        ThreadIntentURLProtocol.onRequest = {
            if ThreadIntentURLProtocol.requests.last?.httpMethod == "POST" {
                ThreadIntentURLProtocol.body = #"{"created_thread":true,"thread_id":9,"thread":{"id":9,"title":"A dictated note","project_id":42},"message":{"id":10}}"#
            } else {
                ThreadIntentURLProtocol.body = projects
            }
        }

        var confirmed = false
        let thread = try await service.saveFirstMessage("  A dictated note  ", projectID: projectID) { node, project in
            XCTAssertEqual(node, selected.endpoint.name)
            XCTAssertEqual(project, "Field notes")
            XCTAssertEqual(ThreadIntentURLProtocol.requests.map(\.httpMethod), ["GET"])
            confirmed = true
        }

        XCTAssertTrue(confirmed)
        XCTAssertEqual(thread.threadID, 9)
        let writes = ThreadIntentURLProtocol.requests.filter { $0.httpMethod == "POST" }
        XCTAssertEqual(writes.map { $0.url?.path }, ["/vault/api/chat/messages"])
        let write = try XCTUnwrap(writes.first)
        var data = write.httpBody
        if data == nil, let stream = write.httpBodyStream {
            stream.open()
            defer { stream.close() }
            var buffer = [UInt8](repeating: 0, count: 1024)
            let count = stream.read(&buffer, maxLength: buffer.count)
            if count > 0 { data = Data(buffer.prefix(count)) }
        }
        let body = try XCTUnwrap(JSONSerialization.jsonObject(with: try XCTUnwrap(data)) as? [String: Any])
        XCTAssertEqual(body["content"] as? String, "A dictated note")
        XCTAssertEqual(body["project_id"] as? Int, 42)
    }

    func testFirstMessageCannotDispatchAfterAccountOrConnectionChange() async throws {
        var selected = try context()
        let service = ScoutThreadActions(current: { selected }, session: session)
        do {
            _ = try await service.saveFirstMessage("Keep this thought", projectID: nil) { _, _ in
                selected = try self.context()
            }
            XCTFail("Expected stale context to block the write")
        } catch {
            XCTAssertEqual(error as? ScoutThreadActionError, .changedConnection)
        }
        XCTAssertTrue(ThreadIntentURLProtocol.requests.isEmpty)
    }

    func testFindThreadCanReadBeyondTheFirstPage() async throws {
        let selected = try context()
        ThreadIntentURLProtocol.onRequest = {
            if ThreadIntentURLProtocol.requests.last?.url?.query == nil {
                ThreadIntentURLProtocol.body = #"{"threads":[{"id":1,"title":"Recent"}],"has_more":true}"#
            } else {
                ThreadIntentURLProtocol.body = #"{"threads":[{"id":2,"title":"Earlier field notes"}],"has_more":false}"#
            }
        }
        let result = try await actions(selected).findThreads("Field notes")
        XCTAssertEqual(result.map(\.threadID), [2])
        XCTAssertEqual(ThreadIntentURLProtocol.requests.last?.url?.query, "limit=200&offset=1")
    }

    func testCheckReplyRequiresTheExactPersistedAssistantMessage() async throws {
        let selected = try context()
        let service = actions(selected)
        let threadID = selected.reference(id: 7, title: "Existing").id
        var messageID = 25
        ThreadIntentURLProtocol.onRequest = {
            if ThreadIntentURLProtocol.requests.last?.url?.path.hasSuffix("/tasks") == true {
                ThreadIntentURLProtocol.body = #"{"tasks":[{"task_id":"task-target","state":"terminal","event_type":"task.completed","completed_message_id":26}]}"#
            } else {
                ThreadIntentURLProtocol.body = """
                {"messages":[{"id":\(messageID),"role":"assistant","content":"Saved reply"}]}
                """
            }
        }

        let unavailable = try await service.checkReply(threadID: threadID, taskID: "task-target")
        XCTAssertEqual(unavailable, .outputUnavailable)

        messageID = 26
        let ready = try await service.checkReply(threadID: threadID, taskID: "task-target")
        XCTAssertEqual(ready, .ready)
    }


    func testPhotoSubmissionUsesCanonicalImageContentAndKeepsPlainTextCompatibility() throws {
        let photo = Data([0xFF, 0xD8, 0xFF])
        let encoded = try JSONEncoder().encode(ScoutChatSubmission.photo(photo, caption: "Field note"))
        let parts = try XCTUnwrap(JSONSerialization.jsonObject(with: encoded) as? [[String: Any]])
        XCTAssertEqual(parts.first?["text"] as? String, "Field note")
        let image = try XCTUnwrap(parts.last?["image_url"] as? [String: String])
        XCTAssertEqual(image["url"], "data:image/jpeg;base64,/9j/")

        let stored = """
        {"id":26,"role":"user","content":"Field note [Image attached]","metadata":{"original_content":\(String(decoding: encoded, as: UTF8.self))}}
        """
        let message = try JSONDecoder().decode(ScoutChatMessageSummary.self, from: Data(stored.utf8))
        XCTAssertEqual(message.photoURL, image["url"])
        let plain = try JSONEncoder().encode(ScoutChatSubmission.text("Field note"))
        XCTAssertEqual(try JSONDecoder().decode(String.self, from: plain), "Field note")
    }

}
