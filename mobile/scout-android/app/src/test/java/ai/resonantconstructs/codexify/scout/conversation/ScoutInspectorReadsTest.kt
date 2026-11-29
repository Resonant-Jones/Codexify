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

class ScoutInspectorReadsTest {
    private fun fixture(use: (MockWebServer, ScoutEndpointProfile, ScoutInspectorReads) -> Unit) {
        val cert = HeldCertificate.Builder().addSubjectAlternativeName("localhost").build()
        val trust = HandshakeCertificates.Builder().addTrustedCertificate(cert.certificate).build()
        MockWebServer().use { server ->
            server.useHttps(HandshakeCertificates.Builder().heldCertificate(cert).build().sslSocketFactory(), false)
            val p = ScoutEndpointProfile(UUID(0, 1), "Fixture", server.url("/vault").toString(),
                ScoutTransport.custom, ScoutAuthMode.localAPIKey)
            val vault = ScoutCredentialVault(object : ScoutCredentialFiles {
                private val records = mutableMapOf<String, ByteArray>()
                override fun read(name: String) = records[name]
                override fun write(name: String, ciphertext: ByteArray) { records[name] = ciphertext }
                override fun remove(name: String) { records.remove(name) }
                override fun key(create: Boolean) = SecretKeySpec(ByteArray(32), "AES")
            })
            vault.saveLocalKey(p, ScoutLocalAPIKey(ScoutEndpointIdentity.from(p)!!.scope, "fixture-key"))
            val transport = ScoutHttpsReads(
                OkHttpClient.Builder().sslSocketFactory(trust.sslSocketFactory(), trust.trustManager),
            ) { 0L }
            use(server, p, ScoutInspectorReads(vault, transport))
        }
    }

    @Test fun linkedDocumentsAndPreviewUseCanonicalRoutesAndExactIdentity() = fixture { server, p, reads ->
        server.enqueue(MockResponse().setBody("""{"ok":true,"documents":[{"id":"doc-a","title":"Notes","relation":"reference"}]}"""))
        val item = (reads.documents(p, 42) as ScoutConversationRead.Page).value.single()
        assertEquals("reference", item.relation)
        val list = server.takeRequest(1, TimeUnit.SECONDS)!!
        assertEquals("/vault/api/threads/42/documents", list.path)
        assertEquals("fixture-key", list.getHeader("X-API-Key"))
        server.enqueue(MockResponse().setBody("""{"id":"doc-b","parsed_text":"Wrong"}"""))
        assertSame(ScoutConversationRead.InvalidResponse, reads.document(p, item.id))
        assertEquals("/vault/api/documents/doc-a?preview=true", server.takeRequest(1, TimeUnit.SECONDS)?.path)
        server.enqueue(MockResponse().setBody("""{"id":"doc-a","parsed_text":"Fixture","text_preview_truncated":false}"""))
        val doc = (reads.document(p, item.id, preview = false) as ScoutConversationRead.Page).value
        assertEquals("Fixture", doc.text)
        assertFalse(doc.truncated)
        assertEquals("/vault/api/documents/doc-a", server.takeRequest(1, TimeUnit.SECONDS)?.path)
    }

    @Test fun generatedDocumentUsesAccountScopedArtifactFallbackOnlyAfterNotFound() = fixture { server, p, reads ->
        server.enqueue(MockResponse().setResponseCode(404))
        server.enqueue(MockResponse().setBody("""{"document_id":"generated-1","content":"Fixture"}"""))
        val result = (reads.document(p, "generated-1") as ScoutConversationRead.Page).value
        assertEquals("Fixture", result.text)
        assertEquals("/vault/api/documents/generated-1?preview=true", server.takeRequest(1, TimeUnit.SECONDS)?.path)
        assertEquals("/vault/api/media/document-artifacts/generated-1?artifact_type=generated",
            server.takeRequest(1, TimeUnit.SECONDS)?.path)
        server.enqueue(MockResponse().setResponseCode(403))
        assertEquals(ScoutConversationRead.HttpFailure(403), reads.document(p, "generated-1"))
        assertEquals(3, server.requestCount)
    }

    @Test fun tracePreservesUnavailableEvidenceAndRejectsCrossThreadData() = fixture { server, p, reads ->
        server.enqueue(MockResponse().setBody(
            """{"thread_id":42,"trace_available":false,"trace_unavailable_reason":"trace_source_unavailable",
               "documents":[],"graph":[]}"""))
        val missing = (reads.trace(p, 42) as ScoutConversationRead.Page).value
        assertFalse(missing.available)
        assertEquals("trace_source_unavailable", missing.reason)
        assertEquals("/vault/api/chat/debug/rag-trace/42/latest", server.takeRequest(1, TimeUnit.SECONDS)?.path)
        server.enqueue(MockResponse().setBody(
            """{"thread_id":42,"trace_available":true,"documents":[{}],"graph":[],"retrieval_policy":{"limit":5}}"""))
        val found = (reads.trace(p, 42) as ScoutConversationRead.Page).value
        assertEquals(1, found.documentCount)
        assertTrue(found.fields.containsKey("retrieval_policy"))
        server.enqueue(MockResponse().setBody("""{"thread_id":17,"trace_available":true}"""))
        assertSame(ScoutConversationRead.InvalidResponse, reads.trace(p, 42))
        server.enqueue(MockResponse().setResponseCode(403))
        assertEquals(ScoutConversationRead.HttpFailure(403), reads.trace(p, 42))
    }
}
