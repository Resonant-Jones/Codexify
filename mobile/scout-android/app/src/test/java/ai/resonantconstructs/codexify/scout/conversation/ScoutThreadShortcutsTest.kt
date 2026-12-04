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

class ScoutThreadShortcutsTest {
    private val cert = HeldCertificate.Builder().addSubjectAlternativeName("localhost").build()
    private val trust = HandshakeCertificates.Builder().addTrustedCertificate(cert.certificate).build()
    private val vault = ScoutCredentialVault(object : ScoutCredentialFiles {
        private val records = mutableMapOf<String, ByteArray>()
        override fun read(name: String) = records[name]
        override fun write(name: String, ciphertext: ByteArray) { records[name] = ciphertext }
        override fun remove(name: String) { records.remove(name) }
        override fun key(create: Boolean) = SecretKeySpec(ByteArray(32), "AES")
    })
    private val client = ScoutThreadShortcuts(vault, ScoutHttpsReads(
        OkHttpClient.Builder().sslSocketFactory(trust.sslSocketFactory(), trust.trustManager)) { 10L }) { 10L }

    @Test fun onlyExactLauncherActionsAreRecognized() {
        assertEquals(ScoutThreadShortcut.List, ScoutThreadShortcut.parse("ai.resonantconstructs.codexify.scout.LIST_THREADS"))
        assertEquals(ScoutThreadShortcut.Create, ScoutThreadShortcut.parse("ai.resonantconstructs.codexify.scout.CREATE_THREAD"))
        assertNull(ScoutThreadShortcut.parse("android.intent.action.VIEW"))
        assertNull(ScoutThreadShortcut.parse("ai.resonantconstructs.codexify.scout.LIST_THREADS.extra"))
    }

    @Test fun captureRequiresExplicitCredentialAndRejectsLateReplacement() {
        server().use { server ->
            val profile = profile(server, ScoutAuthMode.localAPIKey)
            val scope = ScoutEndpointIdentity.from(profile)!!.scope
            assertNull(client.capture(profile))
            vault.saveLocalKey(profile, ScoutLocalAPIKey(scope, "fixture-key"))
            val captured = checkNotNull(client.capture(profile))
            vault.saveLocalKey(profile, ScoutLocalAPIKey(scope, "fixture-new"))
            assertSame(ScoutShortcutResult.SelectionChanged, client.list(captured))
            assertSame(ScoutShortcutResult.SelectionChanged, client.create(captured, "Should not be sent"))
            assertEquals(0, server.requestCount)
        }
    }

    @Test fun listsOneCanonicalPageAndCreatesOnlyAnEmptyThreadUsingTheCapturedAccount() {
        server().use { server ->
            val profile = profile(server, ScoutAuthMode.remoteSession)
            val scope = ScoutEndpointIdentity.from(profile)!!.scope
            vault.saveSession(profile, ScoutAccountSession(scope, "fixture-account", "fixture-user", 1_000L))
            val captured = checkNotNull(client.capture(profile))
            server.enqueue(MockResponse().setBody("""{"ok":true,"threads":[{"id":7,"title":"Fixture"}],"has_more":true}"""))
            val listed = (client.list(captured) as ScoutShortcutResult.Confirmed).value
            assertTrue(listed.mayHaveMore)
            assertEquals(7L, listed.rows.single().id)
            assertEquals("Fixture", listed.rows.single().title)
            val get = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("GET", get.method)
            assertEquals("/node/api/chat/threads?limit=50&offset=0", get.path)
            assertEquals("Bearer fixture-account", get.getHeader("Authorization"))
            assertNull(get.getHeader("X-API-Key"))

            server.enqueue(MockResponse().setResponseCode(201).setBody("""{"ok":true,"id":9,"thread":{"id":9,"title":"Canonical"}}"""))
            val created = (client.create(captured, "  New  ") as ScoutShortcutResult.Confirmed).value
            assertEquals(9L, created.id)
            assertEquals("Canonical", created.title)
            val post = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("POST", post.method)
            assertEquals("/node/api/chat/threads", post.path)
            assertEquals("""{"title":"New"}""", post.body.readUtf8())
            assertEquals("Bearer fixture-account", post.getHeader("Authorization"))
            assertEquals(2, server.requestCount)
        }
    }

    @Test fun acceptanceAndWrongReceiptsNeverConfirmOrReplayAnEmptyWrite() {
        server().use { server ->
            val profile = profile(server, ScoutAuthMode.localAPIKey)
            vault.saveLocalKey(profile, ScoutLocalAPIKey(ScoutEndpointIdentity.from(profile)!!.scope, "fixture-key"))
            val captured = checkNotNull(client.capture(profile))
            server.enqueue(MockResponse().setResponseCode(202).setBody("""{"ok":true,"id":7}"""))
            assertSame(ScoutShortcutResult.WriteUnconfirmed, client.create(captured, "Example"))
            server.enqueue(MockResponse().setBody("""{"ok":true,"id":7,"thread":{"id":8}}"""))
            assertSame(ScoutShortcutResult.WriteUnconfirmed, client.create(captured, "Example"))
            assertEquals(2, server.requestCount)
        }
    }

    private fun server() = MockWebServer().apply {
        useHttps(HandshakeCertificates.Builder().heldCertificate(cert).build().sslSocketFactory(), false)
    }

    private fun profile(server: MockWebServer, mode: ScoutAuthMode) =
        ScoutEndpointProfile(UUID(0, 1), "Fixture", server.url("/node/").toString(), ScoutTransport.custom, mode)
}
