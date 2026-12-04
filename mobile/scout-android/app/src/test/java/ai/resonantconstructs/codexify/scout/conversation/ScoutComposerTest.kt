package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.ScoutAuthFailure
import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutTransport
import java.util.UUID
import org.junit.Assert.*
import org.junit.Test

class ScoutComposerTest {
    private val profile = ScoutEndpointProfile(UUID(0, 4), "Fixture", "https://vault.example/prefix",
        ScoutTransport.custom, ScoutAuthMode.localAPIKey)

    @Test fun firstMessagePromotesIntoPersistedThreadBeforeIndependentCompletion() {
        val flow = ScoutComposer()
        flow.select(profile, null, draft = true)
        flow.current!!.text = "A draft"
        val send = flow.send()!!
        assertNull(flow.request())
        assertNull(flow.send())
        assertTrue(flow.saved(send, ScoutTurnWrite.Confirmed(ScoutPersistedUserMessage(42, 61, true))))
        assertEquals(42L, flow.scope!!.threadID)
        assertEquals(61L, flow.current!!.messageID)
        assertEquals("", flow.current!!.text)
        val reply = flow.request()!!
        val accepted = ScoutAcceptedTurn(42, UUID(0, 9), reply.turnID, false)
        flow.requested(reply, ScoutTurnWrite.Confirmed(accepted))
        assertSame(accepted, flow.current!!.accepted)
        assertEquals(ScoutComposer.Phase.Accepted, flow.current!!.phase)
        assertNull(flow.request())
    }

    @Test fun uncertaintyBlocksDuplicateMessageAfterNavigatingAwayAndBack() {
        val flow = ScoutComposer()
        flow.select(profile, 42)
        flow.current!!.text = "Original"
        val send = flow.send()!!
        flow.saved(send, ScoutTurnWrite.Uncertain())
        flow.select(profile, 77)
        assertEquals(ScoutComposer.Phase.Idle, flow.current!!.phase)
        flow.select(profile, 42)
        assertEquals("Original", flow.current!!.text)
        assertNull(flow.send())
        assertNull(flow.request())
    }

    @Test fun discardReleasesOnlyTheCurrentUnconfirmedDraftAndStartsAnEmptyTurn() {
        val flow = ScoutComposer()
        flow.select(profile, 42, credentialGeneration = 1)
        val held = checkNotNull(flow.current)
        held.text = "Original"
        val submission = checkNotNull(flow.send())
        assertFalse(flow.discardUnconfirmedMessage(held))
        assertFalse(flow.saved(submission, ScoutTurnWrite.Uncertain()))

        flow.select(profile, 42, credentialGeneration = 2)
        assertFalse(flow.discardUnconfirmedMessage(held))
        flow.select(profile, 77, credentialGeneration = 1)
        assertFalse(flow.discardUnconfirmedMessage(held))

        flow.select(profile, 42, credentialGeneration = 1)
        assertEquals("Original", flow.current?.text)
        assertTrue(flow.discardUnconfirmedMessage(held))
        assertNotSame(held, flow.current)
        assertEquals("", flow.current?.text)
        assertEquals(ScoutComposer.Phase.Idle, flow.current?.phase)
        assertNull(flow.current?.messageID)
        assertNull(flow.send())
        assertFalse(flow.discardUnconfirmedMessage(held))
        assertFalse(flow.saved(submission, ScoutTurnWrite.Confirmed(ScoutPersistedUserMessage(42, 71, false))))
    }

    @Test fun oldReceiptDoesNotPromoteOrChainOnAnotherConnectionOrCredential() {
        val flow = ScoutComposer()
        flow.select(profile, null, draft = true)
        flow.current!!.text = "First message"
        val send = flow.send()!!
        flow.select(profile.copy(baseURL = "https://other.example"), 42)
        assertFalse(flow.saved(send, ScoutTurnWrite.Confirmed(ScoutPersistedUserMessage(42, 61, true))))
        assertNull(flow.current!!.messageID)
        flow.select(profile, 42, credentialGeneration = 1)
        assertNull(flow.current!!.messageID)
        flow.select(profile, 42)
        assertEquals(61L, flow.current!!.messageID)
    }

    @Test fun onlyConfirmedPreDispatchFailureEnablesRetry() {
        val flow = ScoutComposer()
        flow.select(profile, 42)
        flow.current!!.text = "Message"
        val send = flow.send()!!
        assertFalse(flow.saved(send, ScoutTurnWrite.NotSent(ScoutAuthFailure.SessionRequired)))
        assertNotNull(flow.send())
    }

    @Test fun unknownCompletionDoesNotAllowAnotherWriteOrLoseThePersistedReceipt() {
        val flow = ScoutComposer()
        flow.select(profile, 42)
        flow.current!!.text = "Message"
        val send = flow.send()!!
        assertTrue(flow.saved(send, ScoutTurnWrite.Confirmed(ScoutPersistedUserMessage(42, 61, false))))
        val reply = flow.request()!!
        flow.requested(reply, ScoutTurnWrite.Uncertain(503))
        flow.select(null, null)
        flow.select(profile, 42)
        assertEquals(61L, flow.current!!.messageID)
        assertEquals(ScoutComposer.Phase.UncertainResponse, flow.current!!.phase)
        assertNull(flow.send())
        assertNull(flow.request())
    }

    @Test fun reopenedComposerBlocksNewWorkAndRestoresTheExactPendingTurn() {
        val composer = ScoutComposer()
        composer.select(profile, threadID = 42)
        val recovery = checkNotNull(composer.recovering())
        assertFalse(composer.current!!.editable)
        assertNull(composer.request())
        val pending = ScoutPendingReply(UUID(0, 401), UUID(0, 402))
        val journal = checkNotNull(ScoutReplyJournalScope.from(profile, 42, null))
        assertTrue(composer.restored(recovery, ScoutPendingReplyRef(journal, pending), unavailable = false))
        val watch = checkNotNull(composer.watched())
        assertEquals(pending.turnID, watch.turnID)
        assertEquals(pending.taskID, watch.taskID)
        assertNull(composer.request())
        assertTrue(composer.resolved(watch, ScoutReplyEvidence.Cancelled))
    }

}
