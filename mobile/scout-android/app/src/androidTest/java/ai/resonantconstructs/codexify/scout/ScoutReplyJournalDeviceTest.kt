package ai.resonantconstructs.codexify.scout

import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutTransport
import ai.resonantconstructs.codexify.scout.conversation.ScoutPendingReply
import ai.resonantconstructs.codexify.scout.conversation.ScoutReplyClaim
import ai.resonantconstructs.codexify.scout.conversation.ScoutReplyJournalScope
import ai.resonantconstructs.codexify.scout.conversation.androidScoutReplyJournal
import androidx.test.platform.app.InstrumentationRegistry
import java.io.File
import java.util.UUID
import org.junit.Assert.*
import org.junit.Test

class ScoutReplyJournalDeviceTest {
    @Test
    fun exactPendingReceiptSurvivesReopeningAndroidStorage() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val profile = ScoutEndpointProfile(UUID.randomUUID(), "Fixture", "https://scout-fixture.invalid/",
            ScoutTransport.custom, ScoutAuthMode.remoteSession)
        val scope = checkNotNull(ScoutReplyJournalScope.from(profile, 42, "fixture-account"))
        val turn = UUID.randomUUID()
        val task = UUID.randomUUID()
        val journal = androidScoutReplyJournal(context)
        try {
            assertSame(ScoutReplyClaim.Added, journal.claim(scope, turn))
            val reopened = androidScoutReplyJournal(context)
            assertEquals(ScoutPendingReply(turn), reopened.read(scope))
            assertTrue(reopened.accepted(scope, turn, task))
            assertEquals(ScoutPendingReply(turn, task), androidScoutReplyJournal(context).read(scope))
            val file = File(context.noBackupFilesDir, "scout-pending-replies/${scope.key}")
            assertEquals("1\n$turn\n$task", file.readText())
            assertFalse(reopened.clear(scope, UUID.randomUUID()))
        } finally {
            assertTrue(journal.clear(scope, turn))
        }
        assertNull(androidScoutReplyJournal(context).read(scope))
    }
}
