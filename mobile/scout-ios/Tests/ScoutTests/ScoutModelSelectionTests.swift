import Foundation
import XCTest
@testable import Scout

private final class ModelTransport: URLProtocol {
    static var replies: [(Int, String)] = []
    static var requests: [URLRequest] = []

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}
    override func startLoading() {
        Self.requests.append(request)
        guard !Self.replies.isEmpty else {
            client?.urlProtocol(self, didFailWithError: URLError(.badServerResponse))
            return
        }
        let (status, body) = Self.replies.removeFirst()
        let response = HTTPURLResponse(url: request.url!, statusCode: status, httpVersion: nil, headerFields: nil)!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data(body.utf8))
        client?.urlProtocolDidFinishLoading(self)
    }
}

@MainActor
final class ScoutModelSelectionTests: XCTestCase {
    private let endpoint = ScoutEndpointProfile(id: UUID(), name: "Fixture", baseURL: "https://node.example.test/vault",
        transportType: .custom, authenticationState: .authenticated, validationState: .reachable, lastConnectedAt: nil)
    private let pair = ScoutModelSelection(providerId: "local", modelId: "a/B:2")
    private let catalog = #"""
    {"providers":[{"id":"local","enabled":true,"authorized":true,"available":true,"truth":{"selectable":true},
      "models":[{"id":"a/B:2","displayName":"Fixture","model_kind":"chat","supports_chat":true}]}]}
    """#
    private let emptyThread = #"{"ok":true,"thread":{"id":8,"thread_config":null}}"#
    private let saved = #"{"ok":true,"thread":{"id":8,"thread_config":{"providerId":"local","modelId":"a/B:2","personaId":"original"}}}"#
    private let accepted = (202, #"{"task_id":"task-1","turn_id":"turn-1"}"#)
    private var session: URLSession!

    override func setUp() {
        super.setUp()
        ModelTransport.requests = []
        ModelTransport.replies = []
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [ModelTransport.self]
        session = URLSession(configuration: config)
    }

    override func tearDown() {
        session.invalidateAndCancel()
        super.tearDown()
    }

    private func scope(_ id: Int? = 8, account: Int = 1) -> ScoutComposerFlow.Scope {
        .init(connection: .init(endpoint: endpoint), threadID: id, accountGeneration: account)
    }

    private func body(_ request: URLRequest) throws -> [String: String] {
        var data = request.httpBody ?? Data()
        if data.isEmpty, let stream = request.httpBodyStream {
            stream.open()
            defer { stream.close() }
            var buffer = [UInt8](repeating: 0, count: 1024)
            while true {
                let count = stream.read(&buffer, maxLength: buffer.count)
                if count <= 0 { break }
                data.append(contentsOf: buffer.prefix(count))
            }
        }
        return try JSONDecoder().decode([String: String].self, from: data)
    }

    private func complete(_ selection: ScoutModelSelection?) async -> ScoutCompleteThreadResult {
        await ScoutGuardianCompleteThreadService.complete(endpoint: endpoint, threadId: 8, apiKey: "fixture",
                                                          selection: selection, session: session)
    }

    func testCatalogRequiresPositiveProviderAndChatEvidence() throws {
        let json = #"""
        {"providers":[
          {"id":"off","enabled":false,"available":true,"authorized":true,"models":[{"id":"a","supports_chat":true}]},
          {"id":"down","enabled":true,"available":false,"authorized":true,"models":[{"id":"b","supports_chat":true}]},
          {"id":"unknown","enabled":true,"available":true,"models":[{"id":"c","supports_chat":true}]},
          {"id":"blocked","enabled":true,"available":true,"authorized":true,"truth":{"selectable":false},
           "models":[{"id":"d","supports_chat":true}]},
          {"id":"local","enabled":true,"available":true,"authorized":true,"models":[
            {"id":"a/B:2","supports_chat":true,"model_kind":"vision_chat"},
            {"id":"a/B:2","supports_chat":true},{"id":"","supports_chat":true},{"id":"default","supports_chat":true},
            {"id":"utility","supports_chat":true,"model_kind":"utility"},{"id":"no","supports_chat":false},
            {"id":"no-text","supports_chat":true,"supports_text_input":false},{"id":"unknown"},
            {"id":"unqualified","supports_chat":true,"release_posture":{"proof_required":true}}]},
          {"id":"other","enabled":true,"available":true,"authorized":true,"models":[{"id":"a/B:2","supports_chat":true}]}]}
        """#
        let snapshot = try JSONDecoder().decode(ScoutLLMCatalogSnapshot.self, from: Data(json.utf8))
        XCTAssertEqual(snapshot.choices.map(\.id), [pair, .init(providerId: "other", modelId: pair.modelId)])
    }

    func testDefaultStillPostsEmptyObjectWithoutAnyModelReads() async throws {
        ModelTransport.replies = [accepted]
        let result = await complete(nil)
        XCTAssertEqual(result.taskId, "task-1")
        XCTAssertEqual(ModelTransport.requests.count, 1)
        XCTAssertEqual(try body(XCTUnwrap(ModelTransport.requests.first)), [:])
    }

    func testBothThreadPathsFreezeThePairAndPreserveMessageIdentity() async throws {
        for id: Int? in [nil, 8] {
            ModelTransport.requests = []
            ModelTransport.replies = [(200, catalog), (200, id == nil ? emptyThread : saved), accepted]
            let flow = ScoutComposerFlow()
            flow.select(scope(id))
            flow.draft = "Unsent\ntext"
            flow.modelPickerPresented = true
            flow.chooseModel(pair, account: "owner", revision: flow.revision)
            flow.modelPickerPresented = false
            let captured = try flow.captureModel(scope: scope(id), account: "owner")
            var writes = 0
            await flow.submit(scope: scope(id), isCurrent: { true }, save: { text in
                writes += 1
                XCTAssertEqual(text, "Unsent\ntext")
                flow.chooseModel(nil, account: "owner", revision: flow.revision)
                return .init(httpStatus: 201, messageId: 42, message: "")
            }, complete: { await self.complete(captured) })
            if id == nil { XCTAssertTrue(flow.promoteDraft(from: scope(nil), to: scope())) }
            XCTAssertEqual(writes, 1)
            XCTAssertEqual(flow.acceptedMessageID, 42)
            XCTAssertEqual(flow.taskID, "task-1")
            flow.chooseModel(nil, account: "owner", revision: flow.revision)
            XCTAssertEqual(flow.selectedModel, pair)
            XCTAssertEqual(ModelTransport.requests.map { $0.url!.path }, [
                "/vault/api/llm/catalog", "/vault/api/chat/threads/8", "/vault/api/chat/8/complete"])
            XCTAssertTrue(ModelTransport.requests.allSatisfy { $0.value(forHTTPHeaderField: "X-API-Key") == "fixture" })
            let request = try XCTUnwrap(ModelTransport.requests.last)
            XCTAssertEqual(request.httpMethod, "POST")
            XCTAssertEqual(try body(request), ["provider": "local", "model": "a/B:2"])
        }
    }

    func testAccountEndpointThreadAndABAChangesDiscardChoices() throws {
        var other = endpoint
        other.baseURL = "https://other.example.test"
        let changed = ScoutComposerFlow.Scope(connection: .init(endpoint: other), threadID: 8, accountGeneration: 1)
        for next in [scope(account: 2), changed, scope(9), scope(nil)] {
            let flow = ScoutComposerFlow()
            flow.select(scope())
            let ticket = flow.revision
            flow.modelPickerPresented = true
            flow.chooseModel(pair, account: "owner", revision: ticket)
            XCTAssertThrowsError(try flow.captureModel(scope: scope(), account: "different"))
            flow.select(next)
            XCTAssertNil(flow.selectedModel)
            XCTAssertFalse(flow.modelPickerPresented)
            flow.select(scope())
            flow.chooseModel(pair, account: "owner", revision: ticket)
            XCTAssertNil(flow.selectedModel)
        }
    }

    func testUnavailableMalformedDeniedOrChangedNeverPostOrFallback() async {
        for replies in [[(200, #"{"providers":[]}"#)], [(200, "{}")], [(403, "{}")],
                        [(200, catalog), (200, saved.replacingOccurrences(of: "a/B:2", with: "changed"))],
                        [(200, catalog), (200, #"{"ok":true,"thread":{"id":8}}"#)],
                        [(200, catalog), (200, #"{"ok":true,"thread":{"id":9,"thread_config":null}}"#)]] {
            ModelTransport.requests = []
            ModelTransport.replies = replies
            let result = await complete(pair)
            XCTAssertTrue(result.modelCheckFailed)
            XCTAssertNil(result.taskId)
            XCTAssertTrue(ModelTransport.requests.allSatisfy { $0.httpMethod == "GET" })
        }
    }

    func testRejectionAndResponseOnlyRecoveryDoNotResubmit() async throws {
        let flow = ScoutComposerFlow()
        flow.select(scope())
        flow.draft = "Send once"
        flow.chooseModel(pair, account: "owner", revision: flow.revision)
        ModelTransport.replies = [(200, catalog), (200, emptyThread), (422, "{}"), accepted]
        var writes = 0
        let captured = try flow.captureModel(scope: scope(), account: "owner")
        await flow.submit(scope: scope(), isCurrent: { true }, save: { _ in
            writes += 1
            return .init(httpStatus: 201, messageId: 42, message: "")
        }, complete: { await self.complete(captured) })
        XCTAssertEqual(flow.phase, .responseRejected)
        XCTAssertTrue(flow.status?.contains("422") == true)
        XCTAssertEqual(flow.selectedModel, pair)
        XCTAssertEqual(ModelTransport.requests.count, 3)
        flow.chooseModel(nil, account: "owner", revision: flow.revision)
        await flow.requestResponse(scope: scope(), isCurrent: { true }) { await self.complete(flow.selectedModel) }
        XCTAssertEqual(flow.phase, .pending)
        XCTAssertEqual(writes, 1)
        XCTAssertEqual(try body(XCTUnwrap(ModelTransport.requests.last)), [:])
    }

    func testSavedChangeRequiresMatchingPriorValueAndReadback() async throws {
        let previous = ScoutModelSelection(providerId: "local", modelId: "old")
        let old = saved.replacingOccurrences(of: "a/B:2", with: "old")
        let receipt = #"{"ok":true,"thread_id":8,"thread_config":{"providerId":"local","modelId":"a/B:2"}}"#
        let models = ScoutModelRequests(endpoint: endpoint, apiKey: "fixture", session: session)
        ModelTransport.replies = [(200, catalog), (200, saved)]
        do {
            try await models.changeSavedModel(threadID: 8, from: previous, to: pair, check: {})
            XCTFail("Stale configuration overwritten")
        } catch ScoutModelRequests.Failure.changed {}
        XCTAssertEqual(ModelTransport.requests.map(\.httpMethod), ["GET", "GET"])
        for readback in [old, saved] {
            ModelTransport.requests = []
            ModelTransport.replies = [(200, catalog), (200, old), (200, receipt), (200, readback)]
            do {
                try await models.changeSavedModel(threadID: 8, from: previous, to: pair, check: {})
                XCTAssertEqual(readback, saved)
            } catch ScoutModelRequests.Failure.unconfirmed { XCTAssertEqual(readback, old) }
            XCTAssertEqual(ModelTransport.requests.map(\.httpMethod), ["GET", "GET", "PATCH", "GET"])
            let patch = try XCTUnwrap(ModelTransport.requests.first { $0.httpMethod == "PATCH" })
            XCTAssertEqual(patch.url?.path, "/vault/api/chat/threads/8/config")
            XCTAssertEqual(try body(patch), ["providerId": "local", "modelId": "a/B:2"])
        }
    }
}
