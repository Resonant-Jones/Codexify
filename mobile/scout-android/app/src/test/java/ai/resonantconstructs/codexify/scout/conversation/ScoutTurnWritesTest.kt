package ai.resonantconstructs.codexify.scout.conversation

import ai.resonantconstructs.codexify.scout.connection.*
import java.util.UUID
import java.util.concurrent.TimeUnit
import javax.crypto.spec.SecretKeySpec
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.SocketPolicy
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.junit.Assert.*
import org.junit.Test

class ScoutTurnWritesTest {
    private val vault = ScoutCredentialVault(object : ScoutCredentialFiles {
        private val records = mutableMapOf<String, ByteArray>()
        override fun read(name: String) = records[name]
        override fun write(name: String, ciphertext: ByteArray) { records[name] = ciphertext }
        override fun remove(name: String) { records.remove(name) }
        override fun key(create: Boolean) = SecretKeySpec(ByteArray(32), "AES")
    })
    private val cert = HeldCertificate.Builder().addSubjectAlternativeName("localhost").build()
    private val trust = HandshakeCertificates.Builder().addTrustedCertificate(cert.certificate).build()
    private val client = ScoutTurnWrites(vault, ScoutHttpsReads(
        OkHttpClient.Builder().sslSocketFactory(trust.sslSocketFactory(), trust.trustManager),
    ) { 10L })
    private val turn = UUID(0, 99)
    private val task = UUID(0, 100)

    private fun server() = MockWebServer().apply {
        useHttps(HandshakeCertificates.Builder().heldCertificate(cert).build().sslSocketFactory(), false)
    }

    private fun profile(server: MockWebServer, mode: ScoutAuthMode = ScoutAuthMode.localAPIKey) =
        ScoutEndpointProfile(UUID(0, 1), "Fixture", server.url("/vault").toString(), ScoutTransport.custom, mode)

    @Test fun existingThreadWriteConfirmsOnlyThePersistedMessage() {
        server().use { server ->
            val p = profile(server)
            val scope = ScoutEndpointIdentity.from(p)!!.scope
            vault.saveLocalKey(p, ScoutLocalAPIKey(scope, "fixture-key"))
            server.enqueue(MockResponse().setBody("""{"ok":true,"message":{"id":61,"thread_id":42},"thread":{"id":42}}"""))
            val result = client.send(p, "  Hello  ", threadID = 42) as ScoutTurnWrite.Confirmed
            assertEquals(61L, result.receipt.messageID)
            assertEquals(42L, result.receipt.threadID)
            assertFalse(result.receipt.createdThread)
            val request = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("/vault/api/chat/42/messages", request.path)
            assertEquals("POST", request.method)
            assertEquals("fixture-key", request.getHeader("X-API-Key"))
            assertEquals(mapOf("role" to JsonPrimitive("user"), "content" to JsonPrimitive("Hello")),
                (Json.parseToJsonElement(request.body.readUtf8()) as JsonObject).toMap())
            assertEquals(1, server.requestCount)
        }
    }

    @Test fun createOnSendAndCompletionHaveDistinctReceiptsAndRoutes() {
        server().use { server ->
            val p = profile(server)
            server.enqueue(MockResponse().setResponseCode(201)
                .setBody("""{"ok":true,"created_thread":true,"thread_id":42,"thread":{"id":42},"message":{"id":61}}"""))
            server.enqueue(MockResponse().setBody(
                """{"ok":true,"acceptance_status":"accepted_degraded","task_id":"$task","turn_id":"$turn","thread_id":42}"""))
            val created = (client.send(p, "First line\nDetails", projectID = 7) as ScoutTurnWrite.Confirmed).receipt
            assertTrue(created.createdThread)
            assertEquals(42L, created.threadID)
            assertEquals(61L, created.messageID)
            val accepted = (client.complete(p, created.threadID, turn) as ScoutTurnWrite.Confirmed).receipt
            assertEquals(task, accepted.taskID)
            assertEquals(turn, accepted.turnID)
            assertTrue(accepted.degraded)
            val initial = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("/vault/api/chat/messages", initial.path)
            val body = Json.parseToJsonElement(initial.body.readUtf8()) as JsonObject
            assertEquals(JsonPrimitive(7), body["project_id"])
            assertEquals(JsonPrimitive("First line"), body["title"])
            assertEquals(JsonNull, body["user_id"])
            val completion = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("/vault/api/chat/42/complete", completion.path)
            assertEquals("""{"turn_id":"$turn"}""", completion.body.readUtf8())
        }
    }

    @Test fun untrustedOrMismatchedReceiptsRemainUnconfirmed() {
        server().use { server ->
            val p = profile(server)
            for (body in listOf("""{"ok":true}""",
                """{"ok":true,"message":{"id":61,"thread_id":5}}""", "<html/>")) {
                server.enqueue(MockResponse().setBody(body))
                assertEquals(ScoutTurnWrite.Uncertain(200), client.send(p, "Hello", threadID = 42))
            }
            for ((thread, returnedTurn) in listOf(7L to turn, 42L to UUID(0, 3))) {
                server.enqueue(MockResponse().setResponseCode(202).setBody(
                    """{"ok":true,"acceptance_status":"accepted","task_id":"$task","turn_id":"$returnedTurn","thread_id":$thread}"""))
                assertEquals(ScoutTurnWrite.Uncertain(202), client.complete(p, 42, turn))
            }
            assertEquals(5, server.requestCount)
        }
    }

    @Test fun rejectedPreparationDoesNotSendAndAmbiguousResponsesDoNotReplay() {
        server().use { server ->
            val local = profile(server)
            val remote = local.copy(authenticationMode = ScoutAuthMode.remoteSession)
            assertEquals(ScoutTurnWrite.NotSent(ScoutAuthFailure.SessionRequired), client.send(remote, "Hello", 42))
            assertSame(ScoutTurnWrite.InvalidInput, client.send(local, "   ", 42))
            assertEquals(0, server.requestCount)
            server.enqueue(MockResponse().setResponseCode(503).setHeader("Retry-After", "0"))
            server.enqueue(MockResponse().setResponseCode(307).setHeader("Location", server.url("/elsewhere")))
            server.enqueue(MockResponse().setSocketPolicy(SocketPolicy.DISCONNECT_AFTER_REQUEST))
            server.enqueue(MockResponse().setBody("""{"ok":true,"message":{"id":99}}"""))
            assertEquals(ScoutTurnWrite.Uncertain(503), client.send(local, "Hello", 42))
            assertEquals(ScoutTurnWrite.Uncertain(307), client.send(local, "Hello", 42))
            assertEquals(ScoutTurnWrite.Uncertain(), client.send(local, "Hello", 42))
            assertEquals(3, server.requestCount)
        }
    }
    @Test fun projectCreationUsesCanonicalRouteAndUnwrappedReceipt() {
        server().use { server ->
            val p = profile(server)
            server.enqueue(MockResponse().setBody("""{"id":7,"name":"General","description":""}"""))
            val created = (client.createProject(p, "  Loose Threads ") as ScoutTurnWrite.Confirmed).receipt
            assertEquals(7L, created.id)
            assertEquals("General", created.name)
            val request = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("POST", request.method)
            assertEquals("/vault/api/projects", request.path)
            assertEquals("""{"name":"Loose Threads"}""", request.body.readUtf8())
            server.enqueue(MockResponse().setBody("""{"ok":false,"id":7,"name":"Sorry"}"""))
            assertEquals(ScoutTurnWrite.Uncertain(200), client.createProject(p, "Another"))
        }
    }

    @Test fun renameBindsReceiptToSelectedThreadAndUsesOneShotPatch() {
        server().use { server ->
            val p = profile(server)
            server.enqueue(MockResponse().setBody("""{"ok":true,"thread":{"id":42,"title":"New title"}}"""))
            assertEquals("New title", (client.renameThread(p, 42, " New title ") as ScoutTurnWrite.Confirmed).receipt)
            val request = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("/vault/api/chat/threads/42", request.path)
            assertEquals("PATCH", request.method)
            assertEquals("""{"title":"New title"}""", request.body.readUtf8())
            server.enqueue(MockResponse().setBody("""{"ok":true,"thread":{"id":11,"title":"Wrong thread"}}"""))
            assertEquals(ScoutTurnWrite.Uncertain(200), client.renameThread(p, 42, "Title"))
            server.enqueue(MockResponse().setResponseCode(503).setHeader("Retry-After", "0"))
            server.enqueue(MockResponse().setBody("""{"ok":true,"thread":{"id":42,"title":"Should not retry"}}"""))
            assertEquals(ScoutTurnWrite.Uncertain(503), client.renameThread(p, 42, "Title"))
            assertEquals(3, server.requestCount)
        }
    }

    @Test fun widgetSavePostsOnlySourceCoordinatesAndExactDestinationUnderAccountAuthority() {
        server().use { server ->
            val local = profile(server)
            val remote = profile(server, ScoutAuthMode.remoteSession)
            val scope = ScoutEndpointIdentity.from(remote)!!.scope
            val source = ScoutWidgetSource(threadID = 42, messageID = 62, markerIndex = 3)
            val new = ScoutWidgetDestination.New("  Example  ")
            assertSame(ScoutTurnWrite.InvalidInput, client.saveWidget(local, source, new))
            assertEquals(ScoutTurnWrite.NotSent(ScoutAuthFailure.SessionRequired), client.saveWidget(remote, source, new))
            assertEquals(0, server.requestCount)
            vault.saveSession(remote, ScoutAccountSession(scope, "fixture-account-session", "fixture-user", 100_000))
            server.enqueue(MockResponse().setResponseCode(201).setBody(
                """{"ok":true,"widget_id":"sw_fixture","revision":1,"provenance":{"source_thread_id":42,"source_message_id":62}}"""))
            val saved = client.saveWidget(remote, source, new) as ScoutTurnWrite.Confirmed
            assertEquals(ScoutSavedWidgetReceipt("sw_fixture", 1), saved.receipt)
            val posted = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("POST", posted.method)
            assertEquals("/vault/api/saved-widgets", posted.path)
            assertEquals("Bearer fixture-account-session", posted.getHeader("Authorization"))
            assertNull(posted.getHeader("X-API-Key"))
            assertEquals(Json.parseToJsonElement(
                """{"thread_id":42,"message_id":62,"artifact_index":3,"name":"Example"}"""),
                Json.parseToJsonElement(posted.body.readUtf8()))

            server.enqueue(MockResponse().setBody("""{"ok":true,"widget_id":"sw_fixture","revision":4}"""))
            val version = ScoutWidgetDestination.Version("sw_fixture", 3)
            val appended = client.saveWidget(remote, source, version) as ScoutTurnWrite.Confirmed
            assertEquals(ScoutSavedWidgetReceipt("sw_fixture", 4), appended.receipt)
            val revision = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("/vault/api/saved-widgets/sw_fixture/revisions", revision.path)
            assertEquals(Json.parseToJsonElement(
                """{"thread_id":42,"message_id":62,"artifact_index":3,"base_revision":3}"""),
                Json.parseToJsonElement(revision.body.readUtf8()))
        }
    }

    @Test fun widgetSaveRejectsWrongReceiptsAndNeverReplaysConflictOrAmbiguity() {
        server().use { server ->
            val remote = profile(server, ScoutAuthMode.remoteSession)
            val scope = ScoutEndpointIdentity.from(remote)!!.scope
            vault.saveSession(remote, ScoutAccountSession(scope, "fixture-account-session", "fixture-user", 100_000))
            val source = ScoutWidgetSource(42, 62, 3)
            val destination = ScoutWidgetDestination.Version("sw_fixture", 2)
            assertSame(ScoutTurnWrite.InvalidInput,
                client.saveWidget(remote, source, ScoutWidgetDestination.Version("sw_../foreign", 2)))
            assertSame(ScoutTurnWrite.InvalidInput,
                client.saveWidget(remote, source.copy(markerIndex = -1), destination))
            assertEquals(0, server.requestCount)

            server.enqueue(MockResponse().setResponseCode(409))
            assertEquals(ScoutTurnWrite.Uncertain(409), client.saveWidget(remote, source, destination))
            server.enqueue(MockResponse().setBody("""{"ok":true,"widget_id":"sw_wrong","revision":3}"""))
            assertEquals(ScoutTurnWrite.Uncertain(200), client.saveWidget(remote, source, destination))
            server.enqueue(MockResponse().setBody("""{"ok":true,"widget_id":"sw_fixture","revision":12}"""))
            assertEquals(ScoutTurnWrite.Uncertain(200), client.saveWidget(remote, source, destination))
            server.enqueue(MockResponse().setResponseCode(201).setBody(
                """{"ok":true,"widget_id":"sw_new","revision":1,"provenance":{"source_thread_id":42,"source_message_id":61}}"""))
            assertEquals(ScoutTurnWrite.Uncertain(201), client.saveWidget(remote, source, ScoutWidgetDestination.New("Example")))
            assertEquals(4, server.requestCount)
        }
    }

    @Test fun completionCannotDispatchWithAReplacementAccountSubject() {
        server().use { server ->
            val remote = profile(server, ScoutAuthMode.remoteSession)
            val scope = ScoutEndpointIdentity.from(remote)!!.scope
            vault.saveSession(remote, ScoutAccountSession(scope, "fixture-account-new", "new-subject", 100_000))
            assertEquals(ScoutTurnWrite.NotSent(ScoutAuthFailure.InvalidSession),
                client.complete(remote, 42, turn, expectedAccountSubject = "prior-subject"))
            assertEquals(0, server.requestCount)
        }
    }

}
