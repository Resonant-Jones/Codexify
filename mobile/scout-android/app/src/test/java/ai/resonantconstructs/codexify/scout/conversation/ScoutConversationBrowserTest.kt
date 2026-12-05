package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.ScoutAuthMode
import ai.resonantconstructs.codexify.scout.connection.ScoutEndpointProfile
import ai.resonantconstructs.codexify.scout.connection.ScoutTransport
import java.util.UUID
import org.junit.Assert.*
import org.junit.Test

class ScoutConversationBrowserTest {
    private val connection = ScoutEndpointProfile(UUID(0, 42), "Fixture", "https://vault.example",
        ScoutTransport.custom, ScoutAuthMode.localAPIKey)
    private val first = ScoutThreadSummary(1, "First", null, null, null, null, null, null)
    private val second = ScoutThreadSummary(2, "Second", null, null, null, null, null, null)
    private val message = ScoutMessage(11, "assistant", "Persisted reply", null, null, null)

    private fun populated() = ScoutConversationBrowserState().apply {
        connection(connection)
        val request = threads.begin(append = false)!!
        threads.complete(request, listOf(first, second), 2)
    }

    @Test fun displayMetadataKeepsDraftAndCurrentReadTicket() {
        val state = populated()
        state.openThread(first)
        val turn = checkNotNull(state.composer.current)
        turn.text = "Unsent draft"
        val pending = checkNotNull(state.messages.begin(append = false))
        val renamed = connection.copy(name = "New name", transport = ScoutTransport.tailscale,
            baseURL = "https://VAULT.example:443")
        state.connection(renamed)

        assertTrue(state.active(renamed, 0))
        assertEquals(connection, state.profile)
        assertEquals(first, state.thread)
        assertSame(turn, state.composer.current)
        assertEquals("Unsent draft", turn.text)
        state.messages.complete(pending, listOf(message), null)
        assertEquals(listOf(message), state.messages.rows)
    }

    @Test fun eachAuthoritySelectorChangeInvalidatesThePreviousWorkspace() {
        val changes = listOf(
            connection.copy(id = UUID(0, 43)) to 0L,
            connection.copy(baseURL = "https://other.example") to 0L,
            connection.copy(baseURL = "https://vault.example:8443") to 0L,
            connection.copy(baseURL = "https://vault.example/tenant") to 0L,
            connection.copy(authenticationMode = ScoutAuthMode.remoteSession) to 0L,
            connection to 1L,
        )
        for ((replacement, generation) in changes) {
            val state = populated()
            state.openThread(first)
            checkNotNull(state.composer.current).text = "Old draft"
            val pending = checkNotNull(state.messages.begin(append = false))
            assertFalse(state.active(replacement, generation))
            state.connection(replacement, generation)
            state.messages.complete(pending, listOf(message), null)

            assertTrue(state.active(replacement, generation))
            assertNull(state.thread)
            assertNull(state.composer.current)
            assertTrue(state.threads.rows.isEmpty())
            assertTrue(state.messages.rows.isEmpty())
        }
    }

    @Test fun replacingARequestOrConnectionDiscardsItsLatePage() {
        val state = populated()
        val old = state.threads.begin(append = true)!!
        val newer = state.threads.begin(append = false)!!
        state.threads.complete(old, listOf(first), null)
        assertTrue(state.threads.rows.isEmpty())
        state.connection(connection.copy(baseURL = "https://other.example"))
        state.threads.complete(newer, listOf(first), null)
        assertTrue(state.threads.rows.isEmpty())
        assertFalse(state.threads.loaded)
    }

    @Test fun lateTranscriptDoesNotReplaceCurrentSelectionEvenWhenReturningToTheSameThread() {
        val state = populated()
        state.openThread(first)
        val original = state.messages.begin(append = false)!!
        state.openThread(second)
        state.openThread(first)
        val current = state.messages.begin(append = false)!!
        state.messages.complete(original, listOf(message), null)
        assertTrue(state.messages.rows.isEmpty())
        state.messages.complete(current, listOf(message), null)
        assertEquals(listOf(message), state.messages.rows)
        state.connection(null)
        assertNull(state.thread)
        assertTrue(state.messages.rows.isEmpty())
        assertTrue(state.threads.rows.isEmpty())
    }

    @Test fun pagingDeduplicatesInServerOrderAndKeepsAContinuationOnTransientFailure() {
        val state = populated()
        val more = state.threads.begin(append = true)!!
        assertEquals(2L, more.offset)
        state.reject(state.threads, more, ScoutConversationRead.Unavailable)
        assertEquals(listOf(first, second), state.threads.rows)
        val retry = state.threads.begin(append = true)!!
        val updated = ScoutThreadSummary(1, "Renamed", null, null, null, null, null, null)
        val third = ScoutThreadSummary(3, "Third", null, null, null, null, null, null)
        state.threads.complete(retry, listOf(updated, third), null)
        assertEquals(listOf(updated, second, third), state.threads.rows)
        assertNull(state.threads.nextOffset)
    }

    @Test fun onlyCurrentAuthorizationFailureClearsBothProjections() {
        val state = populated()
        state.openThread(first)
        val previous = state.messages.begin(append = false)!!
        state.openThread(second)
        val current = state.messages.begin(append = false)!!
        state.reject(state.messages, previous, ScoutConversationRead.HttpFailure(401))
        assertEquals(second, state.thread)
        assertEquals(2, state.threads.rows.size)
        state.reject(state.messages, current, ScoutConversationRead.CredentialsChanged)
        assertNull(state.thread)
        assertTrue(state.threads.rows.isEmpty())
        assertSame(ScoutConversationRead.CredentialsChanged, state.threads.failure)
    }
    @Test fun generalGroupsLegacyThreadsAndFiltersByCanonicalOriginAndTitle() {
        val state = ScoutConversationBrowserState()
        state.connection(connection)
        val general = ScoutProject(8, "Primary", "general", null)
        val alias = ScoutProject(9, "Loose Threads", null, null)
        val project = ScoutProject(10, "Other", null, null)
        val archived = ScoutProject(11, "Archived", null, "2026-11-18")
        val read = state.projects.begin(append = false)!!
        state.completeProjects(read, listOf(general, alias, project, archived))
        assertEquals(listOf(8L, 10L), state.activeProjects.map { it.id })
        assertEquals(8L, state.projectID)
        val page = state.threads.begin(append = false)!!
        fun thread(id: Long, title: String?, bucket: Long?, source: String, archivedAt: String? = null) =
            ScoutThreadSummary(id, title, null, bucket, source, archivedAt, null, null)
        state.threads.complete(page, listOf(
            thread(1, "Alpha", null, "codexify"),
            thread(2, "beta", 999, "openai"),
            thread(3, null, 10, "anthropic"),
            thread(4, "archived", 8, "codexify", "2026-11-18"),
        ), null)

        assertEquals(listOf(1L, 2L), state.visibleThreads("Untitled").map { it.id })
        state.source = ScoutThreadSource.OpenAI
        state.query = " BE "
        assertEquals(listOf(2L), state.visibleThreads("Untitled").map { it.id })
        state.selectProject(10)
        state.source = ScoutThreadSource.All
        state.query = "untit"
        assertEquals(listOf(3L), state.visibleThreads("Untitled").map { it.id })

        val retry = state.projects.begin(append = false)!!
        state.reject(state.projects, retry, ScoutConversationRead.Unavailable)
        state.query = ""
        assertEquals(listOf(1L, 2L, 3L), state.visibleThreads("Untitled").map { it.id })
    }

    @Test fun projectResponseForPreviousProfileCannotChangeSelection() {
        val state = populated()
        val original = state.projects.begin(append = false)!!
        state.connection(connection.copy(baseURL = "https://other.example"))
        state.completeProjects(original, listOf(ScoutProject(1, "General", "general", null)))
        assertNull(state.projectID)
        assertTrue(state.activeProjects.isEmpty())
    }

}
