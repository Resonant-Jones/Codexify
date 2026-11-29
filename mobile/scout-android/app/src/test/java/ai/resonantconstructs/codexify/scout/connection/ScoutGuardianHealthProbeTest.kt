package ai.resonantconstructs.codexify.scout.connection

import java.io.IOException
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

class ScoutGuardianHealthProbeTest {
    private class FixtureFiles : ScoutCredentialFiles {
        private val records = mutableMapOf<String, ByteArray>()
        var unavailable = false

        override fun read(name: String): ByteArray? {
            if (unavailable) throw IOException()
            return records[name]
        }
        override fun write(name: String, ciphertext: ByteArray) { records[name] = ciphertext }
        override fun remove(name: String) { records.remove(name) }
        override fun key(create: Boolean) = SecretKeySpec(ByteArray(32), "AES")
    }

    private val files = FixtureFiles()
    private val vault = ScoutCredentialVault(files)
    private val healthy = """{"status":"ok","service":"core","timestamp":"2026-11-18T20:18:29Z","details":{}}"""
    private val tls = HeldCertificate.Builder().addSubjectAlternativeName("localhost").build()
    private val trust = HandshakeCertificates.Builder().addTrustedCertificate(tls.certificate).build()
    private val probe = ScoutGuardianHealthProbe(vault, ScoutHttpsReads(
        OkHttpClient.Builder().sslSocketFactory(trust.sslSocketFactory(), trust.trustManager),
    ) { 10L })

    private fun server() = MockWebServer().apply {
        useHttps(HandshakeCertificates.Builder().heldCertificate(tls).build().sslSocketFactory(), false)
    }

    private fun profile(server: MockWebServer) = ScoutEndpointProfile(
        UUID(0, 1), "fixture", server.url("/vault/").toString(), ScoutTransport.localNetwork, ScoutAuthMode.localAPIKey,
    )

    @Test fun scopedHealthRoutePreservesBasePathAndReportsOnlyReachability() {
        server().use { server ->
            val profile = profile(server)
            val scope = ScoutEndpointIdentity.from(profile)!!.scope
            vault.saveLocalKey(profile, ScoutLocalAPIKey(scope, "fixture-key"))
            server.enqueue(MockResponse().setBody(healthy))
            assertEquals(ScoutHealthResult.Reachable("2026-11-18T20:18:29Z"), probe.check(profile))
            val request = server.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("/vault/health", request.path)
            assertEquals("fixture-key", request.getHeader("X-API-Key"))
        }
    }

    @Test fun genericOrMalformedSuccessDoesNotEstablishReachability() {
        server().use { server ->
            val profile = profile(server)
            for (body in listOf("<html>ok</html>", healthy + "[]", healthy.replace("{}", "[]"),
                healthy.replace("\"core\"", "\"other\""), healthy.replace("2026-11-18T20:18:29Z", ""),
                healthy.replace("\"ok\"", "\"degraded\""), "{}")) {
                server.enqueue(MockResponse().setBody(body))
                assertSame(ScoutHealthResult.InvalidResponse, probe.check(profile))
            }
        }
    }

    @Test fun custodyErrorsAndMissingRemoteSessionStopBeforeDispatch() {
        server().use { server ->
            val local = profile(server)
            val remote = local.copy(authenticationMode = ScoutAuthMode.remoteSession)
            assertEquals(ScoutHealthResult.InvalidConnection(ScoutAuthFailure.SessionRequired), probe.check(remote))
            files.unavailable = true
            assertEquals(ScoutHealthResult.CustodyFailure(ScoutCredentialException.Reason.Unavailable), probe.check(local))
            assertEquals(0, server.requestCount)
        }
    }

    @Test fun onlyCanonicalPersonalSessionDenialRemovesTheSession() {
        server().use { server ->
            val remote = profile(server).copy(authenticationMode = ScoutAuthMode.remoteSession)
            val scope = ScoutEndpointIdentity.from(remote)!!.scope
            val account = ScoutAccountSession(scope, "fixture-account", "fixture-subject", 20)
            vault.saveSession(remote, account)
            for (status in listOf(403, 401)) {
                val response = MockResponse().setResponseCode(status)
                if (status == 403) response.setHeader("X-Guardian-Auth-Failure", "ACCOUNT_SESSION_INVALID")
                server.enqueue(response)
                assertEquals(ScoutHealthResult.Denied(status), probe.check(remote))
                assertNotNull(vault.loadSession(remote))
            }
            server.enqueue(MockResponse().setResponseCode(401)
                .setHeader("X-Guardian-Auth-Failure", "ACCOUNT_SESSION_INVALID"))
            assertEquals(ScoutHealthResult.Denied(401), probe.check(remote))
            assertNull(vault.loadSession(remote))
            repeat(3) {
                assertEquals("Bearer fixture-account", server.takeRequest(1, TimeUnit.SECONDS)?.getHeader("Authorization"))
            }
        }
    }

    @Test fun redirectsAndServerFailuresAreUnexpectedResponses() {
        server().use { server ->
            val profile = profile(server)
            for (status in listOf(302, 503)) {
                server.enqueue(MockResponse().setResponseCode(status).setBody(healthy))
                assertEquals(ScoutHealthResult.UnexpectedStatus(status), probe.check(profile))
            }
        }
    }
}
