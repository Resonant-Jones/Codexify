package ai.resonantconstructs.codexify.scout.connection

import java.util.UUID
import java.util.concurrent.TimeUnit
import okhttp3.OkHttpClient
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.junit.Assert.*
import org.junit.Test

class ScoutHttpsReadsTest {
    private val certificate = HeldCertificate.Builder().addSubjectAlternativeName("localhost").build()
    private val serverKeys = HandshakeCertificates.Builder().heldCertificate(certificate).build()
    private val clientTrust = HandshakeCertificates.Builder().addTrustedCertificate(certificate.certificate).build()
    private val client = ScoutHttpsReads(
        OkHttpClient.Builder().sslSocketFactory(clientTrust.sslSocketFactory(), clientTrust.trustManager),
    ) { 100L }

    private fun secureServer() = MockWebServer().apply { useHttps(serverKeys.sslSocketFactory(), false) }
    private fun profile(server: MockWebServer) = ScoutEndpointProfile(
        UUID(0, 1), "TLS fixture", server.url("/").toString(), ScoutTransport.custom, ScoutAuthMode.localAPIKey,
    )
    private fun key(profile: ScoutEndpointProfile) = ScoutLocalAPIKey(ScoutEndpointIdentity.from(profile)!!.scope, "fixture-key")

    @Test fun trustedTlsReadUsesOnlySelectedHeaderAndIgnoresCookies() {
        secureServer().use { server ->
            server.enqueue(MockResponse().setHeader("Set-Cookie", "ambient=fixture").setBody("first"))
            server.enqueue(MockResponse().setBody("second"))
            val profile = profile(server)
            val url = server.url("/health?detail=true").toString()
            val first = client.get(profile, profile.id, url, profile.authenticationMode, key(profile)) as ScoutReadResult.Response
            assertEquals(200, first.status)
            assertEquals("first", first.body.toString(Charsets.UTF_8))
            client.get(profile, profile.id, url, profile.authenticationMode)
            val firstRequest = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("/health?detail=true", firstRequest.path)
            assertEquals("fixture-key", firstRequest.getHeader("X-API-Key"))
            assertNull(firstRequest.getHeader("Authorization"))
            val secondRequest = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertNull(secondRequest.getHeader("X-API-Key"))
            assertNull(secondRequest.getHeader("Cookie"))
        }
    }

    @Test fun sameOriginAndCrossOriginRedirectsAreNeverFollowed() {
        secureServer().use { source ->
            secureServer().use { other ->
                source.enqueue(MockResponse().setResponseCode(302).setHeader("Location", source.url("/elsewhere")))
                source.enqueue(MockResponse().setResponseCode(307).setHeader("Location", other.url("/elsewhere")))
                val profile = profile(source)
                val url = source.url("/health").toString()
                for (status in listOf(302, 307)) {
                    val result = client.get(profile, profile.id, url, profile.authenticationMode, key(profile))
                    assertEquals(status, (result as ScoutReadResult.Response).status)
                    assertEquals("/health", source.takeRequest(1, TimeUnit.SECONDS)?.path)
                }
                assertEquals(2, source.requestCount)
                assertEquals(0, other.requestCount)
            }
        }
    }

    @Test fun rejectedTargetsAndMissingCredentialsNeverReachTheWire() {
        secureServer().use { source ->
            secureServer().use { other ->
                val profile = profile(source)
                val url = source.url("/health").toString()
                val remote = profile.copy(authenticationMode = ScoutAuthMode.remoteSession)
                assertEquals(ScoutReadResult.Rejected(ScoutAuthFailure.SessionRequired),
                    client.get(remote, remote.id, url, remote.authenticationMode))
                assertEquals(ScoutReadResult.Rejected(ScoutAuthFailure.WrongOrigin),
                    client.get(profile, profile.id, other.url("/health").toString(), profile.authenticationMode, key(profile)))
                assertEquals(ScoutReadResult.Rejected(ScoutAuthFailure.InvalidTarget),
                    client.get(profile, profile.id, profile.baseURL + "x/../health", profile.authenticationMode, key(profile)))
                assertEquals(0, source.requestCount)
                assertEquals(0, other.requestCount)
            }
        }
    }

    @Test fun platformTrustRejectsUntrustedCertificate() {
        secureServer().use { server ->
            val profile = profile(server)
            val result = ScoutHttpsReads().get(profile, profile.id, profile.baseURL, profile.authenticationMode, key(profile))
            assertSame(ScoutReadResult.Unavailable, result)
            assertEquals(0, server.requestCount)
        }
    }

    @Test fun contentLengthAndChunkedResponsesAreBounded() {
        secureServer().use { server ->
            val large = "x".repeat(2_097_153)
            server.enqueue(MockResponse().setBody(large))
            server.enqueue(MockResponse().setChunkedBody(large, 16384))
            val profile = profile(server)
            repeat(2) {
                assertSame(ScoutReadResult.BodyTooLarge,
                    client.get(profile, profile.id, profile.baseURL, profile.authenticationMode))
            }
            assertEquals(2, server.requestCount)
        }
    }
}
