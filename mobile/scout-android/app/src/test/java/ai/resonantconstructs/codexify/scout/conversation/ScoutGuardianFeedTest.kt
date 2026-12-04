package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutTransport
import java.util.UUID
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class ScoutGuardianFeedTest {
    private val profile = ScoutEndpointProfile(UUID(0, 1), "Fixture", "https://vault.example",
        ScoutTransport.custom, ScoutAuthMode.localAPIKey)
    private val first = ScoutThreadSummary(17, "First", null, null, null, null, null, null)
    private val second = ScoutThreadSummary(18, "Second", null, null, null, null, null, null)
    private val receipt = ScoutReplyReceipt(UUID(0, 4), UUID(0, 5), "task.completed", 68, "terminal")

    @Test fun feedKeepsServerOrderAndMarksIncompleteCoverage() = runBlocking {
        val client = ScoutGuardianFeed(
            { ScoutConversationRead.Page(ScoutThreadPage(listOf(first, second), null)) },
            { _, threadID, offset ->
                when {
                    threadID == 18L -> ScoutConversationRead.Unavailable
                    offset == 0L -> ScoutConversationRead.Page(ScoutReplyReceiptPage(listOf(receipt), 1))
                    else -> ScoutConversationRead.Page(ScoutReplyReceiptPage(listOf(receipt), null))
                }
            },
        )
        val snapshot = (client.read(profile) as ScoutConversationRead.Page).value
        assertTrue(snapshot.partial)
        assertEquals(1, snapshot.rows.size)
        assertEquals(first.id, snapshot.rows.single().thread.id)
        assertSame(receipt, snapshot.rows.single().receipt)
    }

    @Test fun authorityLossDiscardsAllPreviouslyReadReceipts() = runBlocking {
        val client = ScoutGuardianFeed(
            { ScoutConversationRead.Page(ScoutThreadPage(listOf(first, second), null)) },
            { _, threadID, _ ->
                if (threadID == 17L) ScoutConversationRead.Page(ScoutReplyReceiptPage(listOf(receipt), null))
                else ScoutConversationRead.HttpFailure(403)
            },
        )
        assertEquals(ScoutConversationRead.HttpFailure(403), client.read(profile))
    }

    @Test fun selectedFeedRowAttachesOnlyUnderTheCurrentProfile() {
        val state = ScoutConversationBrowserState()
        state.connection(profile)
        val result = ScoutConversationRead.Page(ScoutFeedSnapshot(listOf(ScoutFeedRow(first, receipt)), false))
        val original = state.beginFeed()!!
        state.connection(profile.copy(baseURL = "https://different.example"))
        state.completeFeed(original, result)
        assertNull(state.feed)
        state.openThread(first)
        assertNull(state.thread)

        state.connection(profile)
        val fresh = state.beginFeed()!!
        state.completeFeed(fresh, result)
        state.openThread(first)
        assertEquals(first.id, state.thread?.id)
    }
}
