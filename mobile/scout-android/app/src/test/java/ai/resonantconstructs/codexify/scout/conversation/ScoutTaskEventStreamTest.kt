package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.*
import java.io.IOException
import java.util.UUID
import java.util.concurrent.TimeUnit
import javax.crypto.spec.SecretKeySpec
import kotlinx.coroutines.runBlocking
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import okio.Buffer
import org.junit.Assert.*
import org.junit.Test

class ScoutTaskEventStreamTest {
    private val task = UUID(0, 2)
    private val turn = UUID(0, 3)
    private val watched = ScoutWatchedReply(42, task, turn)

    private fun frame(id: String, event: String, thread: Long = 42, state: String = "",
        taskID: UUID = task, turnID: UUID = turn) =
        "id: $id\r\nevent: $event\r\ndata: " +
            """{"task_id":"$taskID","turn_id":"$turnID","thread_id":$thread,"state":"$state"}""" + "\r\n\r\n"

    @Test fun decodingRejectsOtherTasksThreadsTurnsAndNonMonotonicCursors() {
        val data = ": heartbeat\n\nretry: 3000\n\n" +
            frame("1-0", "task.state", state = "STREAMING") +
            frame("2-0", "task.state", state = "AWAITING_FIRST_TOKEN") +
            frame("2-0", "task.state", state = "STREAMING") +
            frame("3-0", "task.completed", thread = 41) +
            frame("4-0", "task.completed", taskID = UUID(0, 5)) +
            frame("5-0", "task.completed", turnID = UUID(0, 6)) +
            frame("6-0", "task.state", state = "STREAMING") +
            frame("7-0", "task.completed") +
            frame("8-0", "task.failed")
        val seen = mutableListOf<ScoutTaskNotification>()
        consumeScoutTaskEvents(Buffer().writeUtf8(data), watched, "1-0") { seen += it }
        assertEquals(listOf("2-0", "6-0", "7-0"), seen.map { it.cursor })
        assertEquals(listOf(ScoutReplyProgress.Preparing, ScoutReplyProgress.Writing, null), seen.map { it.progress })
        assertTrue(seen.last().terminalHint)
        assertTrue(seen.take(2).none { it.terminalHint })
    }

    @Test fun partialTerminalFramesDoNotAdvanceTheCursorAndOversizedFramesFail() {
        val seen = mutableListOf<ScoutTaskNotification>()
        val partial = frame("7-0", "task.completed").removeSuffix("\r\n")
        consumeScoutTaskEvents(Buffer().writeUtf8(partial), watched, "0-0") { seen += it }
        assertTrue(seen.isEmpty())
        val oversized = Buffer().writeUtf8("data: " + "a".repeat(70_000) + "\n\n")
        assertThrows(IOException::class.java) {
            consumeScoutTaskEvents(oversized, watched, "0-0") { seen += it }
        }
        assertTrue(seen.isEmpty())
    }

    @Test fun streamUsesCanonicalTaskRouteAuthAndResumeCursor() = runBlocking {
        val cert = HeldCertificate.Builder().addSubjectAlternativeName("localhost").build()
        val trust = HandshakeCertificates.Builder().addTrustedCertificate(cert.certificate).build()
        val serverContext = HandshakeCertificates.Builder().heldCertificate(cert).build()
        MockWebServer().use { server ->
            server.useHttps(serverContext.sslSocketFactory(), false)
            server.enqueue(MockResponse().setHeader("Content-Type", "text/event-stream")
                .setChunkedBody(frame("2-0", "task.state", state = "STREAMING") + frame("3-0", "task.completed"), 19))
            val vault = ScoutCredentialVault(object : ScoutCredentialFiles {
                private val records = mutableMapOf<String, ByteArray>()
                override fun read(name: String) = records[name]
                override fun write(name: String, ciphertext: ByteArray) { records[name] = ciphertext }
                override fun remove(name: String) { records.remove(name) }
                override fun key(create: Boolean) = SecretKeySpec(ByteArray(32), "AES")
            })
            val endpoint = ScoutEndpointProfile(UUID(0, 7), "Fixture", server.url("/vault").toString(),
                ScoutTransport.custom, ScoutAuthMode.remoteSession)
            val scope = ScoutEndpointIdentity.from(endpoint)!!.scope
            vault.saveSession(endpoint, ScoutAccountSession(scope, "fixture-account", "fixture-user", 20))
            val events = ScoutTaskEventStream(vault, ScoutHttpsReads(
                OkHttpClient.Builder().sslSocketFactory(trust.sslSocketFactory(), trust.trustManager),
            ) { 10L })
            val seen = mutableListOf<ScoutTaskNotification>()
            val result = events.observe(endpoint, watched, "1-5") { seen += it }
            assertTrue(result is ScoutScopedRead.Completed)
            assertEquals(listOf("2-0", "3-0"), seen.map { it.cursor })
            val request = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("/vault/api/tasks/$task/events?last_id=1-5", request.path)
            assertEquals("text/event-stream", request.getHeader("Accept"))
            assertEquals("Bearer fixture-account", request.getHeader("Authorization"))
            assertNull(request.getHeader("X-API-Key"))
        }
    }
}
