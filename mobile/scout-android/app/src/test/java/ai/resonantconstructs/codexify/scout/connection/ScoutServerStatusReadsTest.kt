package ai.resonantconstructs.codexify.scout.connection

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

class ScoutServerStatusReadsTest {
    private fun fixture(run: (MockWebServer, ScoutEndpointProfile, ScoutServerStatusReads) -> Unit) {
        val cert = HeldCertificate.Builder().addSubjectAlternativeName("localhost").build()
        val trust = HandshakeCertificates.Builder().addTrustedCertificate(cert.certificate).build()
        MockWebServer().use { server ->
            server.useHttps(HandshakeCertificates.Builder().heldCertificate(cert).build().sslSocketFactory(), false)
            val profile = ScoutEndpointProfile(UUID(0, 4), "Fixture", server.url("/vault").toString(),
                ScoutTransport.custom, ScoutAuthMode.localAPIKey)
            val vault = ScoutCredentialVault(object : ScoutCredentialFiles {
                override fun read(name: String): ByteArray? = null
                override fun write(name: String, ciphertext: ByteArray) = Unit
                override fun remove(name: String) = Unit
                override fun key(create: Boolean) = SecretKeySpec(ByteArray(32), "AES")
            })
            val transport = ScoutHttpsReads(
                OkHttpClient.Builder().sslSocketFactory(trust.sslSocketFactory(), trust.trustManager),
            ) { 0L }
            var time = 0L
            run(server, profile, ScoutServerStatusReads(vault, transport) { time += 3_000_000; time })
        }
    }

    @Test fun guardianReachabilityAndLlmDownAreSeparateEvidence() = fixture { server, profile, reads ->
        server.enqueue(MockResponse().setBody("""{"status":"ok","service":"core","timestamp":"fixture","details":{}}"""))
        server.enqueue(MockResponse().setResponseCode(503).setBody(
            """{"status":"down","service":"llm","timestamp":"fixture","release_hold":true,
               "details":{"provider":"local","model":"fixture-model","models_available":false}}"""))
        val core = reads.guardian(profile)
        assertEquals(ScoutHealthResult.Reachable("fixture"), core.value)
        assertEquals(3L, core.latencyMillis)
        val model = reads.model(profile)
        assertEquals(503, model.httpStatus)
        assertEquals(3L, model.latencyMillis)
        val snapshot = (model.value as ScoutConversationRead.Page).value
        assertEquals("down", snapshot.status)
        assertEquals("local", snapshot.provider)
        assertEquals("fixture-model", snapshot.model)
        assertEquals(false, snapshot.modelsAvailable)
        assertEquals(true, snapshot.releaseHold)
        assertEquals("/vault/health", server.takeRequest(1, TimeUnit.SECONDS)?.path)
        assertEquals("/vault/api/health/llm", server.takeRequest(1, TimeUnit.SECONDS)?.path)
    }

    @Test fun catalogUsesCanonicalFieldsAndKeepsDeniedAndMalformedSeparate() = fixture { server, profile, reads ->
        server.enqueue(MockResponse().setBody("""{"providers":[{"id":"local","displayName":"Local",
            "enabled":true,"available":false,"models":[{"id":"test","displayName":"Fixture Model","supports_chat":true}]}]}"""))
        val catalog = (reads.catalog(profile).value as ScoutConversationRead.Page).value.single()
        assertEquals("Local", catalog.name)
        assertEquals(false, catalog.available)
        assertEquals("Fixture Model", catalog.models.single().name)
        assertEquals(true, catalog.models.single().chat)
        assertEquals("/vault/api/llm/catalog", server.takeRequest(1, TimeUnit.SECONDS)?.path)
        server.enqueue(MockResponse().setResponseCode(403).setBody("""{"providers":[]}"""))
        assertEquals(ScoutConversationRead.HttpFailure(403), reads.catalog(profile).value)
        server.enqueue(MockResponse().setBody("""{"status":"ok","service":"core"}"""))
        assertSame(ScoutConversationRead.InvalidResponse, reads.model(profile).value)
    }
}
