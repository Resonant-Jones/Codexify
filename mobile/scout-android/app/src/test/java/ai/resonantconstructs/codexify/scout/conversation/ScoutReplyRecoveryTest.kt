package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutTransport
import java.util.UUID
import okio.Buffer
import org.junit.Assert.*
import org.junit.Test

class ScoutReplyRecoveryTest {
    private val profile = ScoutEndpointProfile(UUID(0, 1), "Test", "https://vault.example",
        ScoutTransport.custom, ScoutAuthMode.localAPIKey)
    private val task = UUID(0, 2)

    @Test fun completedReceiptNeedsTheMatchingPersistedAssistant() {
        val composer = ScoutComposer()
        composer.select(profile, 42)
        val request = composer.request()!!
        composer.requested(request, ScoutTurnWrite.Confirmed(ScoutAcceptedTurn(42, task, request.turnID, false)))
        val watched = composer.watched()!!
        val receipt = ScoutReplyReceipt(task, request.turnID, "task.completed", 63)
        val complete = scoutReplyEvidence(watched, listOf(receipt))
        assertFalse(composer.resolved(watched, complete))
        assertFalse(composer.resolved(watched, complete, listOf(
            ScoutMessage(63, "user", "Question", null, null, request.turnID.toString()),
            ScoutMessage(64, "assistant", "Another turn", null, null, request.turnID.toString()),
            ScoutMessage(63, "assistant", "Wrong turn", null, null, UUID(0, 5).toString()),
        )))
        assertEquals(ScoutComposer.Phase.Accepted, composer.current!!.phase)
        assertTrue(composer.resolved(watched, complete, listOf(
            ScoutMessage(63, "assistant", "Persisted", null, null, request.turnID.toString()),
        )))
        assertEquals(ScoutComposer.Phase.ReplySaved, composer.current!!.phase)
        assertNull(composer.watched())
    }

    @Test fun uncertainAcceptanceRecoversOnlyAnUnambiguousExactTurn() {
        val composer = ScoutComposer()
        composer.select(profile, 42)
        val request = composer.request()!!
        composer.requested(request, ScoutTurnWrite.Uncertain())
        val watched = composer.watched()!!
        val exact = ScoutReplyReceipt(task, request.turnID, "task.cancelled", null)
        assertSame(ScoutReplyEvidence.Pending, scoutReplyEvidence(watched,
            listOf(ScoutReplyReceipt(task, UUID(0, 9), "task.cancelled", null))))
        assertSame(ScoutReplyEvidence.Pending, scoutReplyEvidence(watched,
            listOf(exact, ScoutReplyReceipt(UUID(0, 3), request.turnID, "task.completed", 82))))
        assertTrue(composer.resolved(watched, scoutReplyEvidence(watched, listOf(exact))))
        assertEquals(ScoutComposer.Phase.ReplyCancelled, composer.current!!.phase)
        assertTrue(composer.current!!.editable)
    }

    @Test fun oldFailureCannotAttachAfterThreadOrCredentialSwitch() {
        val composer = ScoutComposer()
        composer.select(profile, 42)
        val request = composer.request()!!
        composer.requested(request, ScoutTurnWrite.Confirmed(ScoutAcceptedTurn(42, task, request.turnID, false)))
        val watched = composer.watched()!!
        val failed = scoutReplyEvidence(watched, listOf(ScoutReplyReceipt(task, request.turnID, "task.failed", null)))
        composer.select(profile, 43)
        assertFalse(composer.resolved(watched, failed))
        composer.select(profile, 42, credentialGeneration = 2)
        assertFalse(composer.resolved(watched, failed))
        composer.select(profile, 42)
        assertTrue(composer.resolved(watched, failed))
        assertEquals(ScoutComposer.Phase.ReplyFailed, composer.current!!.phase)
    }

    @Test fun exactNonterminalReceiptRestoresTheTaskLocatorWithoutReissuingCompletion() {
        val remote = profile.copy(authenticationMode = ScoutAuthMode.remoteSession)
        val scope = ScoutReplyJournalScope.from(remote, 42, "fixture-account")!!
        val otherAccount = ScoutReplyJournalScope.from(remote, 42, "other-fixture-account")!!
        val files = object : ScoutReplyJournalFiles {
            private val data = mutableMapOf<String, ByteArray>()
            override fun read(key: String) = data[key]
            override fun write(key: String, bytes: ByteArray) { data[key] = bytes }
            override fun delete(key: String) { data.remove(key) }
        }
        val turnID = UUID(0, 7)
        assertSame(ScoutReplyClaim.Added, ScoutReplyJournal(files).claim(scope, turnID))
        val reopened = ScoutReplyJournal(files)
        val composer = ScoutComposer()
        composer.select(remote, 42)
        val recovery = composer.recovering()!!
        assertTrue(composer.restored(recovery, ScoutPendingReplyRef(scope, reopened.read(scope)!!), unavailable = false))
        val originalWatch = ScoutWatchedReply(42, null, turnID)
        assertEquals(originalWatch, composer.watched())
        assertNull(composer.request())

        val receipt = ScoutReplyReceipt(task, turnID, null, null)
        val located = scoutReplyEvidence(originalWatch, listOf(receipt)) as ScoutReplyEvidence.LocatedTask
        assertFalse(composer.resolved(originalWatch, located))
        assertFalse(reopened.accepted(otherAccount, turnID, located.taskID))
        assertTrue(reopened.accepted(scope, turnID, located.taskID))
        val bound = composer.bindRecoveredTask(originalWatch, located.taskID)!!
        assertEquals(ScoutWatchedReply(42, task, turnID), bound)
        assertEquals(ScoutPendingReply(turnID, task), ScoutReplyJournal(files).read(scope))
        assertNull(ScoutReplyJournal(files).read(otherAccount))
        assertNull(composer.bindRecoveredTask(originalWatch, UUID(0, 8)))
        assertNull(composer.request())
        assertEquals(ScoutComposer.Phase.UncertainResponse, composer.current!!.phase)

        val frame = Buffer().writeUtf8(
            "id: 10-0\nevent: task.state\ndata: {\"task_id\":\"$task\",\"thread_id\":42," +
                "\"turn_id\":\"$turnID\",\"state\":\"STREAMING\"}\n\n",
        )
        val events = mutableListOf<ScoutTaskNotification>()
        consumeScoutTaskEvents(frame, bound, "0-0", events::add)
        assertEquals(ScoutReplyProgress.Writing, events.single().progress)
        assertEquals(ScoutComposer.Phase.UncertainResponse, composer.current!!.phase)
        assertSame(ScoutReplyEvidence.Pending, scoutReplyEvidence(bound, listOf(receipt)))
    }

    @Test fun nonterminalReceiptsRefuseAmbiguousWrongAndStaleTaskBinding() {
        val scope = ScoutReplyJournalScope.from(profile, 42, null)!!
        val turnID = UUID(0, 7)
        val composer = ScoutComposer()
        composer.select(profile, 42)
        val recovery = composer.recovering()!!
        composer.restored(recovery, ScoutPendingReplyRef(scope, ScoutPendingReply(turnID)), unavailable = false)
        val watched = composer.watched()!!
        val receipt = ScoutReplyReceipt(task, turnID, null, null)
        assertSame(ScoutReplyEvidence.Pending, scoutReplyEvidence(watched,
            listOf(ScoutReplyReceipt(task, UUID(0, 9), null, null))))
        assertSame(ScoutReplyEvidence.Pending, scoutReplyEvidence(watched,
            listOf(receipt, ScoutReplyReceipt(UUID(0, 3), turnID, null, null))))
        composer.select(profile, 42, credentialGeneration = 1)
        assertNull(composer.bindRecoveredTask(watched, task))
        assertNull(composer.watched())
    }
}
