import Foundation
import XCTest
@testable import Scout

final class ScoutPushWatchRoutingTests: XCTestCase {
    func testUnexpiredWatchRoutesBeyond64AndExpiresOrSessionChangeRemovesIt() throws {
        let now = Date()
        let generation = UUID()
        let watches = (0..<80).map { index in
            ScoutPushWatch(id: UUID(), generation: generation, scope: "account", sessionGeneration: 7,
                           taskID: "task-\(index)", threadID: index + 1, expiresAt: now.addingTimeInterval(60))
        }
        var saved: [ScoutPushWatch] = []
        for watch in watches { saved = ScoutPushWatch.retaining(saved, adding: watch, now: now, sessionGeneration: 7) }
        saved = try JSONDecoder().decode([ScoutPushWatch].self, from: JSONEncoder().encode(saved))
        XCTAssertEqual(saved.count, 80)
        XCTAssertEqual(ScoutPushWatch.route(watches[0].id, in: saved, scope: "account", now: now, sessionGeneration: 7)?.taskID, "task-0")
        XCTAssertNil(ScoutPushWatch.route(watches[0].id, in: saved, scope: "other", now: now, sessionGeneration: 7))
        XCTAssertNil(ScoutPushWatch.route(watches[0].id, in: saved, scope: "account", now: now.addingTimeInterval(61), sessionGeneration: 7))
        XCTAssertNil(ScoutPushWatch.route(watches[0].id, in: saved, scope: "account", now: now, sessionGeneration: 8))
    }
}
