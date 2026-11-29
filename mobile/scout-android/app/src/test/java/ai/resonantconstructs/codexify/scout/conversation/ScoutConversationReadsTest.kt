package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.*
import java.util.UUID
import java.util.concurrent.TimeUnit
import javax.crypto.spec.SecretKeySpec
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.junit.Assert.*
import org.junit.Test

class ScoutConversationReadsTest {
    private val vault = ScoutCredentialVault(object : ScoutCredentialFiles {
        private val records = mutableMapOf<String, ByteArray>()
        override fun read(name: String) = records[name]
        override fun write(name: String, ciphertext: ByteArray) { records[name] = ciphertext }
        override fun remove(name: String) { records.remove(name) }
        override fun key(create: Boolean) = SecretKeySpec(ByteArray(32), "AES")
    })
    private val tls = HeldCertificate.Builder().addSubjectAlternativeName("localhost").build()
    private val trust = HandshakeCertificates.Builder().addTrustedCertificate(tls.certificate).build()
    private fun client(afterRequest: (() -> Unit)? = null): ScoutConversationReads {
        val builder = OkHttpClient.Builder().sslSocketFactory(trust.sslSocketFactory(), trust.trustManager)
        if (afterRequest != null) builder.addInterceptor { chain ->
            chain.proceed(chain.request()).also { afterRequest() }
        }
        return ScoutConversationReads(vault, ScoutHttpsReads(builder) { 10L })
    }

    private fun server() = MockWebServer().apply {
        useHttps(HandshakeCertificates.Builder().heldCertificate(tls).build().sslSocketFactory(), false)
    }

    private fun profile(server: MockWebServer, mode: ScoutAuthMode = ScoutAuthMode.localAPIKey) =
        ScoutEndpointProfile(UUID(0, 1), "Fixture", server.url("/vault/").toString(), ScoutTransport.custom, mode)

    private val threads = """{"ok":true,"threads":[{"id":42,"title":"Notes","project_id":3,"origin_system":"codexify"}],
        "offset":50,"next_offset":51,"has_more":true}"""
    // Imported timestamps can put a higher ID before a lower one in the persisted display order.
    private val messages = """{"ok":true,"total":55,"has_more":true,
        "messages":[{"id":24,"thread_id":42,"role":"user","content":"Question"},
                    {"id":23,"thread_id":42,"role":"assistant","content":"Answer","turn_id":"fixture-turn"}]}"""

    @Test fun threadPageUsesCanonicalPathAndServerOffset() {
        server().use { server ->
            server.enqueue(MockResponse().setBody(threads))
            val p = profile(server)
            val scope = ScoutEndpointIdentity.from(p)!!.scope
            vault.saveLocalKey(p, ScoutLocalAPIKey(scope, "fixture-key"))
            val page = (client().threads(p, 50) as ScoutConversationRead.Page).value
            assertEquals(51L, page.nextOffset)
            val thread = page.threads.single()
            assertEquals(42L, thread.id)
            assertEquals("Notes", thread.title)
            assertEquals(3L, thread.projectID)
            val request = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("/vault/api/chat/threads?limit=50&offset=50", request.path)
            assertEquals("fixture-key", request.getHeader("X-API-Key"))
        }
    }

    @Test fun persistedMessagesPreserveServerOrderAndTurnLineage() {
        server().use { server ->
            server.enqueue(MockResponse().setBody(messages))
            val page = (client().messages(profile(server), 42, 50) as ScoutConversationRead.Page).value
            assertEquals(listOf(24L, 23L), page.messages.map { it.id })
            assertEquals("fixture-turn", page.messages.last().turnID)
            assertEquals(52L, page.nextOffset)
            assertEquals(55L, page.total)
            assertEquals("/vault/api/chat/42/messages?limit=50&offset=50",
                server.takeRequest(1, TimeUnit.SECONDS)?.path)
        }
    }

    @Test fun transcriptFindsVisibleTailWhenTotalIncludesHiddenEvidenceAndLoadsOlderWithoutOverlap() {
        server().use { server ->
            val reads = client()
            val p = profile(server)
            fun queue(offset: Int, limit: Int = 50) {
                val rows = (offset + 1..73).take(limit).joinToString(",") {
                    """{"id":$it,"thread_id":42,"role":"user"}"""
                }
                val hasMore = rows.isNotEmpty() && (73 - offset >= limit)
                server.enqueue(MockResponse().setBody(
                    """{"ok":true,"total":150,"has_more":$hasMore,"messages":[$rows]}"""
                ))
            }
            listOf(0, 100, 50, 23).forEach { queue(it) }
            queue(0, 23)
            val latest = (reads.transcript(p, 42) as ScoutConversationRead.Page).value
            assertEquals((24L..73L).toList(), latest.messages.map { it.id })
            assertEquals(23L, latest.nextOffset)
            val older = (reads.transcript(p, 42, latest.nextOffset) as ScoutConversationRead.Page).value
            assertEquals((1L..23L).toList(), older.messages.map { it.id })
            assertNull(older.nextOffset)
            assertEquals(listOf(0, 100, 50, 23).map { "/vault/api/chat/42/messages?limit=50&offset=$it" } +
                "/vault/api/chat/42/messages?limit=23&offset=0",
                List(5) { server.takeRequest(1, TimeUnit.SECONDS)?.path })
        }
    }

    @Test fun malformedAndCrossThreadResponsesAreNotEmptySuccesses() {
        server().use { server ->
            val reads = client()
            val p = profile(server)
            for (body in listOf(messages.replace("\"thread_id\":42", "\"thread_id\":11"),
                messages.replace("\"id\":23", "\"id\":24"), """{"ok":true,"messages":[]}""", "{", "<html/>")) {
                server.enqueue(MockResponse().setBody(body))
                assertSame(ScoutConversationRead.InvalidResponse, reads.messages(p, 42))
            }
            server.enqueue(MockResponse().setBody("""{"ok":true,"messages":[],"total":0,"has_more":false}"""))
            val page = (reads.messages(p, 42) as ScoutConversationRead.Page).value
            assertTrue(page.messages.isEmpty())
            assertNull(page.nextOffset)
        }
    }

    @Test fun remoteModeNeverFallsBackAndSessionChangesDiscardResponse() {
        server().use { server ->
            val local = profile(server)
            val remote = local.copy(authenticationMode = ScoutAuthMode.remoteSession)
            val scope = ScoutEndpointIdentity.from(local)!!.scope
            vault.saveLocalKey(local, ScoutLocalAPIKey(scope, "fixture-key"))
            assertEquals(ScoutConversationRead.Rejected(ScoutAuthFailure.SessionRequired), client().threads(remote))
            assertEquals(0, server.requestCount)
            vault.saveSession(remote, ScoutAccountSession(scope, "fixture-account", "fixture-subject", 20))
            server.enqueue(MockResponse().setBody(threads))
            assertSame(ScoutConversationRead.CredentialsChanged,
                client { vault.removeSession(remote) }.threads(remote, 50))
            val request = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("Bearer fixture-account", request.getHeader("Authorization"))
            assertNull(request.getHeader("X-API-Key"))
        }
    }

    @Test fun deniedOrInvalidRequestsCannotReturnAPage() {
        server().use { server ->
            val p = profile(server)
            val reads = client()
            assertSame(ScoutConversationRead.InvalidRequest, reads.messages(p, 0))
            assertSame(ScoutConversationRead.InvalidRequest, reads.threads(p, -1))
            assertEquals(0, server.requestCount)
            server.enqueue(MockResponse().setResponseCode(403).setBody(threads))
            assertEquals(ScoutConversationRead.HttpFailure(403), reads.threads(p, 50))
        }
    }
    @Test fun projectsReadMountedRouteAndDecodeCanonicalAndCompatibleEnvelopes() {
        server().use { server ->
            val p = profile(server)
            val reads = client()
            val projects = """[{"id":9,"name":"Primary","system_role":"general"},{"id":10,"name":"Other"}]"""
            for (body in listOf(projects, """{"projects":$projects}""")) {
                server.enqueue(MockResponse().setBody(body))
                val result = (reads.projects(p) as ScoutConversationRead.Page).value
                assertEquals(listOf(9L, 10L), result.map { it.id })
                assertTrue(result.first().isGeneral)
                assertFalse(result.last().isGeneral)
                assertEquals("/vault/api/projects", server.takeRequest(1, TimeUnit.SECONDS)?.path)
            }
            for (body in listOf("{}", """[{"id":"9","name":"Bad id"}]""", """[{"id":9,"name":" "}]""")) {
                server.enqueue(MockResponse().setBody(body))
                assertSame(ScoutConversationRead.InvalidResponse, reads.projects(p))
            }
        }
    }

    @Test fun taskReceiptsAreScopedToCanonicalThreadAndPagination() {
        server().use { server ->
            val p = profile(server)
            val reads = client()
            val task = UUID(0, 7)
            val turn = UUID(0, 8)
            val body = """{"ok":true,"thread_id":42,"tasks":[{"task_id":"$task","turn_id":"$turn",
                "event_type":"task.completed","completed_message_id":63}],"has_more":true,"next_offset":51}"""
            server.enqueue(MockResponse().setBody(body))
            val page = (reads.taskReceipts(p, 42, 50) as ScoutConversationRead.Page).value
            val receipt = page.receipts.single()
            assertEquals(task, receipt.taskID)
            assertEquals(turn, receipt.turnID)
            assertEquals(63L, receipt.messageID)
            assertEquals(51L, page.nextOffset)
            assertEquals("/vault/api/chat/threads/42/tasks?limit=50&offset=50",
                server.takeRequest(1, TimeUnit.SECONDS)?.path)
            server.enqueue(MockResponse().setBody(body.replace("\"thread_id\":42", "\"thread_id\":43")))
            assertSame(ScoutConversationRead.InvalidResponse, reads.taskReceipts(p, 42, 50))
        }
    }

}
