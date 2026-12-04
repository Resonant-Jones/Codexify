package ai.resonantconstructs.codexify.scout.library

import ai.resonantconstructs.codexify.scout.connection.*
import ai.resonantconstructs.codexify.scout.conversation.ScoutConversationRead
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

class ScoutLibraryReadsTest {
    private val profile = ScoutEndpointProfile(UUID(0, 1), "Fixtures", "https://vault.example:8443/scout/",
        ScoutTransport.custom, ScoutAuthMode.localAPIKey)

    @Test fun projectionPreservesFamiliesAndRejectsInvalidContinuation() {
        val bytes = """{"documents":[{"id":8,"artifact_type":"uploaded","title":"Notes"},
            {"id":8,"artifact_type":"generated","title":"Report"},{"id":9,"artifact_type":"unknown"}],
            "count":3,"next_offset":13}""".encodeToByteArray()
        val page = projectLibraryPage(bytes, ScoutLibrarySource.Documents, 10)
        assertEquals(13L, page.next)
        assertTrue(page.incomplete)
        assertEquals(listOf("uploaded_document:8", "generated_document:8"), page.items.map { it.id })
        assertThrows(IllegalArgumentException::class.java) {
            projectLibraryPage(bytes, ScoutLibrarySource.Documents, 11)
        }
    }

    @Test fun previewLinksRemainOnExactHttpsOrigin() {
        assertEquals("https://vault.example:8443/media/fixture?q=1", scoutMediaURL(profile, "/media/fixture?q=1"))
        assertEquals("https://VAULT.EXAMPLE:8443/media/fixture", scoutMediaURL(profile, "https://VAULT.EXAMPLE:8443/media/fixture"))
        for (unsafe in listOf("http://vault.example:8443/media", "//other.example:8443/file",
            "https://vault.example/file", "https://user@vault.example:8443/file", "/path#fragment")) {
            assertNull(scoutMediaURL(profile, unsafe))
        }
    }

    @Test fun documentIdentifiersAreEncodedAndTextDoesNotSplitSurrogates() {
        val doc = ScoutLibraryResource(ScoutLibrarySource.Documents, "Quarter α/#", "generated_document",
            "Fixture", null, null, null)
        assertEquals("/api/media/document-artifacts/Quarter%20%CE%B1%2F%23?artifact_type=generated", scoutDocumentPath(doc))
        val invalid = ScoutLibraryResource(ScoutLibrarySource.Documents, "..", "generated_document", null, null, null, null)
        assertNull(scoutDocumentPath(invalid))
        val text = "a".repeat(8191) + "😀" + "suffix"
        val end = scoutTextPageEnd(text, 0)
        assertEquals(8191, end)
        assertEquals(text.length, scoutTextPageEnd(text, end))
    }

    @Test fun listAndPreviewUseScopedRoutesAndValidateDocumentIdentity() {
        val cert = HeldCertificate.Builder().addSubjectAlternativeName("localhost").build()
        val trust = HandshakeCertificates.Builder().addTrustedCertificate(cert.certificate).build()
        val serverContext = HandshakeCertificates.Builder().heldCertificate(cert).build()
        MockWebServer().use { server ->
            server.useHttps(serverContext.sslSocketFactory(), false)
            val p = profile.copy(baseURL = server.url("/scout/").toString())
            val vault = fixtureVault()
            val scope = ScoutEndpointIdentity.from(p)!!.scope
            vault.saveLocalKey(p, ScoutLocalAPIKey(scope, "fixture-key"))
            val client = ScoutLibraryReads(vault,
                ScoutHttpsReads(OkHttpClient.Builder().sslSocketFactory(trust.sslSocketFactory(), trust.trustManager)) { 0L })
            server.enqueue(MockResponse().setBody("""{"images":[],"count":0,"next_offset":null}"""))
            assertTrue(client.page(p, ScoutLibrarySource.GeneratedImages, 20) is ScoutConversationRead.Page)
            val images = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("/scout/api/media/images?limit=100&offset=20&tag=generated", images.path)
            assertEquals("fixture-key", images.getHeader("X-API-Key"))
            server.enqueue(MockResponse().setBody("""{"documents":[{"id":"g-8","artifact_type":"generated","title":"Notes"}],"count":1,"next_offset":null}"""))
            val item = (client.page(p, ScoutLibrarySource.Documents) as ScoutConversationRead.Page).value.items.single()
            assertEquals("/scout/api/media/document-artifacts?limit=100&offset=0",
                server.takeRequest(1, TimeUnit.SECONDS)?.path)
            server.enqueue(MockResponse().setBody("""{"id":"g-7","artifact_type":"generated","content":"Wrong"}"""))
            assertSame(ScoutConversationRead.InvalidResponse, client.preview(p, item))
            assertEquals("/scout/api/media/document-artifacts/g-8?artifact_type=generated", server.takeRequest(1, TimeUnit.SECONDS)?.path)
            server.enqueue(MockResponse().setBody("""{"id":"g-8","artifact_type":"generated","content":"Exact"}"""))
            val preview = (client.preview(p, item) as ScoutConversationRead.Page).value as ScoutLibraryPreview.Text
            assertEquals("Exact", preview.value)
        }
    }
    @Test fun widgetProjectionBindsFamilyRevisionAndPagination() {
        val bytes = """{"widgets":[{"widget_id":"sw_saved","name":"Fixture","current_revision":3},
            {"widget_id":"sw_../other","name":"Wrong","current_revision":1},
            {"widget_id":"sw_without_version","name":"Wrong","current_revision":0}],"count":3,"next_offset":23}""".encodeToByteArray()
        val page = projectLibraryPage(bytes, ScoutLibrarySource.Widgets, 20)
        assertEquals(23L, page.next)
        assertTrue(page.incomplete)
        val widget = page.items.single()
        assertEquals("saved_widget:sw_saved", widget.id)
        assertEquals(3L, widget.widgetRevision)
        assertFalse(widget.image)
        assertNull(scoutDocumentPath(widget))
    }

    @Test fun savedWidgetReadsRequireAccountAndBindEveryVersionReceipt() {
        val cert = HeldCertificate.Builder().addSubjectAlternativeName("localhost").build()
        val trust = HandshakeCertificates.Builder().addTrustedCertificate(cert.certificate).build()
        val serverContext = HandshakeCertificates.Builder().heldCertificate(cert).build()
        MockWebServer().use { server ->
            server.useHttps(serverContext.sslSocketFactory(), false)
            val local = profile.copy(baseURL = server.url("/scout/").toString())
            val remote = local.copy(authenticationMode = ScoutAuthMode.remoteSession)
            val vault = fixtureVault()
            val scope = ScoutEndpointIdentity.from(remote)!!.scope
            vault.saveLocalKey(local, ScoutLocalAPIKey(scope, "fixture-key"))
            val client = ScoutLibraryReads(vault,
                ScoutHttpsReads(OkHttpClient.Builder().sslSocketFactory(trust.sslSocketFactory(), trust.trustManager)) { 0L })

            assertSame(ScoutConversationRead.InvalidRequest, client.page(local, ScoutLibrarySource.Widgets))
            assertEquals(ScoutAuthFailure.SessionRequired,
                (client.page(remote, ScoutLibrarySource.Widgets) as ScoutConversationRead.Rejected).reason)
            assertEquals(0, server.requestCount)
            vault.saveSession(remote, ScoutAccountSession(scope, "fixture-session", "fixture-account", 100_000L))

            server.enqueue(MockResponse().setBody("""{"widgets":[{"widget_id":"sw_saved","name":"Widget","current_revision":2}],"count":1,"next_offset":null}"""))
            val widget = (client.page(remote, ScoutLibrarySource.Widgets) as ScoutConversationRead.Page).value.items.single()
            val listed = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("/scout/api/saved-widgets?limit=100&offset=0", listed.path)
            assertEquals("Bearer fixture-session", listed.getHeader("Authorization"))
            assertNull(listed.getHeader("X-API-Key"))
            assertNull(listed.getHeader("Cookie"))

            server.enqueue(MockResponse().setBody("""{"widget_id":"sw_wrong","revisions":[{"revision":2}]}"""))
            assertSame(ScoutConversationRead.InvalidResponse, client.preview(remote, widget))
            assertEquals("/scout/api/saved-widgets/sw_saved/revisions", server.takeRequest(1, TimeUnit.SECONDS)?.path)

            server.enqueue(MockResponse().setBody("""{"widget_id":"sw_saved","revisions":[{"revision":1},{"revision":2}]}"""))
            val history = (client.preview(remote, widget) as ScoutConversationRead.Page).value as ScoutLibraryPreview.WidgetRevisions
            assertEquals(listOf(2L, 1L), history.revisions)
            assertEquals("/scout/api/saved-widgets/sw_saved/revisions", server.takeRequest(1, TimeUnit.SECONDS)?.path)
            assertEquals(3, server.requestCount)

            server.enqueue(MockResponse().setBody("""{"widget_id":"sw_saved","revision":2,"artifact_snapshot":{"version":1,"kind":"sandbox","html":"<button>Fixture</button>"}}"""))
            assertSame(ScoutConversationRead.InvalidResponse, client.widget(remote, widget, 1))
            assertEquals("/scout/api/saved-widgets/sw_saved/revisions/1", server.takeRequest(1, TimeUnit.SECONDS)?.path)

            server.enqueue(MockResponse().setBody("""{"widget_id":"sw_saved","revision":1,"artifact_snapshot":{"version":1,"kind":"sandbox","html":"<button>Fixture</button>"}}"""))
            assertTrue(client.widget(remote, widget, 1) is ScoutConversationRead.Page)
            val launched = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("/scout/api/saved-widgets/sw_saved/revisions/1", launched.path)
            assertEquals("GET", launched.method)
            assertEquals("Bearer fixture-session", launched.getHeader("Authorization"))
            assertNull(launched.getHeader("X-API-Key"))
        }
    }

    private fun fixtureVault() = ScoutCredentialVault(object : ScoutCredentialFiles {
        private val stored = mutableMapOf<String, ByteArray>()
        override fun read(name: String) = stored[name]
        override fun write(name: String, ciphertext: ByteArray) { stored[name] = ciphertext }
        override fun remove(name: String) { stored.remove(name) }
        override fun key(create: Boolean) = SecretKeySpec(ByteArray(32), "AES")
    })

}
