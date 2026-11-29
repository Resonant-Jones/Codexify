package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutTransport
import java.io.IOException
import java.util.UUID
import org.junit.Assert.*
import org.junit.Test

class ScoutReplyJournalTest {
    private val profile = ScoutEndpointProfile(UUID(0, 1), "Fixture", "https://vault.example/node/",
        ScoutTransport.custom, ScoutAuthMode.remoteSession)
    private val scope = ScoutReplyJournalScope.from(profile, 50, "fixture-subject")!!
    private val turn = UUID(0, 2)
    private val task = UUID(0, 3)
    private val files = Files()

    @Test fun anExistingClaimSurvivesReopenAndCannotBeClaimedAgain() {
        val first = ScoutReplyJournal(files)
        assertSame(ScoutReplyClaim.Added, first.claim(scope, turn))
        val reopened = ScoutReplyJournal(files)
        assertEquals(ScoutPendingReply(turn), reopened.read(scope))
        assertEquals(ScoutPendingReply(turn), (reopened.claim(scope, UUID(0, 4)) as ScoutReplyClaim.Existing).pending)
        assertEquals(ScoutPendingReply(turn), (reopened.claim(scope, turn) as ScoutReplyClaim.Existing).pending)
        assertTrue(reopened.accepted(scope, turn, task))
        assertEquals(ScoutPendingReply(turn, task), ScoutReplyJournal(files).read(scope))
        assertFalse(reopened.accepted(scope, turn, UUID(0, 5)))
        assertFalse(reopened.clear(scope, UUID(0, 4)))
        assertTrue(reopened.clear(scope, turn))
        assertNull(first.read(scope))
    }

    @Test fun scopeBindsCanonicalEndpointThreadProfileModeAndAccountWithoutStoringThem() {
        val same = profile.copy(name = "Renamed", baseURL = "https://VAULT.EXAMPLE:443/node", transport = ScoutTransport.tailscale)
        assertEquals(scope.key, ScoutReplyJournalScope.from(same, 50, "fixture-subject")?.key)
        val otherScopes = listOf(
            ScoutReplyJournalScope.from(profile.copy(id = UUID(0, 99)), 50, "fixture-subject"),
            ScoutReplyJournalScope.from(profile.copy(baseURL = "https://vault.example/node2"), 50, "fixture-subject"),
            ScoutReplyJournalScope.from(profile, 51, "fixture-subject"),
            ScoutReplyJournalScope.from(profile, 50, "another-subject"),
            ScoutReplyJournalScope.from(profile.copy(authenticationMode = ScoutAuthMode.localAPIKey), 50, null),
        )
        val journal = ScoutReplyJournal(files)
        journal.claim(scope, turn)
        for (candidate in otherScopes.filterNotNull()) {
            assertNotEquals(scope.key, candidate.key)
            assertNull(journal.read(candidate))
        }
        assertNull(ScoutReplyJournalScope.from(profile, 50, null))
        assertNull(ScoutReplyJournalScope.from(profile, 0, "fixture-subject"))
        val stored = files.data.getValue(scope.key).decodeToString()
        assertEquals("1\n$turn\n", stored)
        assertFalse(stored.contains("fixture"))
    }

    @Test fun missingWriteVerificationAndMalformedRecordsPreventClaiming() {
        val journal = ScoutReplyJournal(files)
        files.dropWrites = true
        assertThrows(IOException::class.java) { journal.claim(scope, turn) }
        files.dropWrites = false
        files.data[scope.key] = "not a receipt".encodeToByteArray()
        assertThrows(IOException::class.java) { journal.claim(scope, turn) }
        assertThrows(IOException::class.java) { journal.clear(scope, turn) }
    }

    private class Files : ScoutReplyJournalFiles {
        val data = mutableMapOf<String, ByteArray>()
        var dropWrites = false
        override fun read(key: String): ByteArray? = data[key]
        override fun write(key: String, bytes: ByteArray) { if (!dropWrites) data[key] = bytes }
        override fun delete(key: String) { data.remove(key) }
    }
}
