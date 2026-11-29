package ai.resonantconstructs.codexify.scout.connection

import java.net.InetSocketAddress
import java.net.Proxy
import java.util.UUID
import java.util.concurrent.TimeUnit
import okhttp3.FormBody
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.SocketPolicy
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.junit.Assert.*
import org.junit.Test

class ScoutHostedAuthServiceTest {
    private val profile = ScoutEndpointProfile(UUID(0, 1), "Hosted", "https://preview.codexify.space/",
        ScoutTransport.custom, ScoutAuthMode.remoteSession)
    private val scope = ScoutEndpointIdentity.from(profile)!!.scope
    private val access = ScoutHostedAccess(scope, "fixture-ingress", 100_000L)
    private val stored = ScoutStoredAccess(access, "fixture-renewal")

    @Test
    fun wireRejectsNoncanonicalTargetsAndMixedSelectorsBeforeDispatch() {
        val request = checkNotNull(ScoutHostedAuthProtocol.refresh(profile, stored))
        assertTrue(ScoutHostedAuthProtocol.permits(request))
        val client = ScoutHttpsReads(OkHttpClient.Builder().addInterceptor {
            throw AssertionError("Refused request reached transport")
        }) { 10L }
        for (unsafe in listOf(
            request.newBuilder().url(request.url.newBuilder().port(8443).build()).build(),
            request.newBuilder().url(request.url.newBuilder().addQueryParameter("x", "1").build()).build(),
            request.newBuilder().url("https://unapproved.example/cdn-cgi/access/oauth/token").build(),
            request.newBuilder().header("Authorization", "Bearer fixture-ingress").build(),
            request.newBuilder().header("X-API-Key", "fixture-key").build(),
            request.newBuilder().header("Cookie", "fixture=cookie").build(),
        )) assertNull(client.hostedAuth(unsafe))
        assertNull(ScoutHostedAuthProtocol.refresh(profile.copy(id = UUID(0, 9)), stored))
        assertNull(ScoutHostedAuthProtocol.revokeIngress(profile.copy(id = UUID(0, 9)), stored))
    }

    @Test
    fun hostedWireUsesTlsAndDoesNotFollowIssuerRedirects() {
        val host = "resonant-constructs.cloudflareaccess.com"
        val cert = HeldCertificate.Builder().addSubjectAlternativeName(host).build()
        val trust = HandshakeCertificates.Builder().addTrustedCertificate(cert.certificate).build()
        val serverCerts = HandshakeCertificates.Builder().heldCertificate(cert).build()
        MockWebServer().use { proxy ->
            proxy.useHttps(serverCerts.sslSocketFactory(), true)
            proxy.enqueue(MockResponse().setSocketPolicy(SocketPolicy.UPGRADE_TO_SSL_AT_END))
            proxy.enqueue(MockResponse().setResponseCode(302).addHeader("Location", "https://$host/other"))
            proxy.enqueue(MockResponse().setResponseCode(500))
            val transport = ScoutHttpsReads(OkHttpClient.Builder()
                .sslSocketFactory(trust.sslSocketFactory(), trust.trustManager)
                .proxy(Proxy(Proxy.Type.HTTP, InetSocketAddress(proxy.hostName, proxy.port)))
                .addInterceptor { chain ->
                    assertTrue(chain.request().body?.isOneShot() == true)
                    chain.proceed(chain.request())
                }) { 10L }
            val service = ScoutHostedAuthService(transport::hostedAuth) { 10L }
            assertEquals(ScoutHostedAuthResult.HttpFailure(302), service.refresh(profile, stored))
            val tunnel = proxy.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("CONNECT", tunnel.method)
            val sent = proxy.takeRequest(1, TimeUnit.SECONDS)!!
            assertEquals("POST", sent.method)
            assertEquals("/cdn-cgi/access/oauth/token", sent.path)
            assertNull(sent.getHeader("Authorization"))
            assertNull(sent.getHeader("Cookie"))
            assertTrue(sent.body.readUtf8().contains("refresh_token=fixture-renewal"))
            assertEquals(2, proxy.requestCount)
        }
    }

    @Test
    fun refreshAndRevocationKeepRenewalMaterialOutOfRequestHeaders() {
        val captured = mutableListOf<Request>()
        val service = ScoutHostedAuthService({ request ->
            captured += request
            wire(request, """{"token_type":"Bearer","access_token":"fixture-rotated","expires_in":60}""")
        }) { 10L }
        val renewed = (service.refresh(profile, stored) as ScoutHostedAuthResult.Confirmed).value
        assertEquals("fixture-rotated", renewed.admission.token)
        assertEquals("fixture-renewal", renewed.refreshToken)
        assertEquals(scope, renewed.admission.scope)
        assertTrue(service.revokeIngress(profile, renewed) is ScoutHostedAuthResult.Confirmed)
        assertTrue(service.revokeIngress(profile, ScoutStoredAccess(access, null)) is ScoutHostedAuthResult.Confirmed)
        for (request in captured) {
            assertNull(request.header("Authorization"))
            assertNull(request.header("X-Guardian-Account-Session"))
        }
        assertEquals("refresh_token", fields(captured[0])["grant_type"])
        assertEquals("https://preview.codexify.space", fields(captured[0])["resource"])
        assertEquals("fixture-renewal", fields(captured[1])["token"])
        assertEquals("refresh_token", fields(captured[1])["token_type_hint"])
        assertEquals("fixture-ingress", fields(captured[2])["token"])
        assertEquals("access_token", fields(captured[2])["token_type_hint"])
    }

    @Test
    fun sessionExchangeRequiresNativeAdmissionThenExplicitIssuance() {
        val id = UUID(0, 2)
        val seen = mutableListOf<Request>()
        var issueHeader: String? = null
        val service = ScoutHostedAuthService({ request ->
            seen += request
            if (request.method == "PUT") wire(request, """{"attempt_id":"$id","stages":{}}""", admission = "edge-consumed")
            else wire(request, """{"token":"fixture-session","user_id":"fixture-person","expires_at":100}""", issued = issueHeader)
        }) { 10L }
        fun attempt() = checkNotNull(ScoutHostedAuthProtocol.beginHandoff(profile, 10L, id))
        fun callback(operation: ScoutHostedAuthProtocol.HandoffAttempt) = "ai.resonantconstructs.codexify.scout://access-callback" +
            "?code=${"a".repeat(43)}&state=${operation.browserURL.queryParameter("scout_state")}"

        val unqualified = attempt()
        assertEquals(ScoutHostedAuthResult.Rejected(ScoutHostedAuthFailure.QualificationRequired),
            service.exchangeSession(profile, unqualified, callback(unqualified), access))
        assertTrue(seen.isEmpty())

        val noIssuance = attempt()
        assertTrue(service.qualify(profile, noIssuance, access) is ScoutHostedAuthResult.Confirmed)
        assertSame(ScoutHostedAuthResult.InvalidResponse, service.exchangeSession(profile, noIssuance, callback(noIssuance), access))

        issueHeader = "true"
        val qualified = attempt()
        assertTrue(service.qualify(profile, qualified, access) is ScoutHostedAuthResult.Confirmed)
        val issued = service.exchangeSession(profile, qualified, callback(qualified), access) as ScoutHostedAuthResult.Confirmed
        assertEquals("fixture-person", issued.value.userID)
        assertEquals(scope, issued.value.scope)
        assertEquals(listOf("PUT", "POST", "PUT", "POST"), seen.map { it.method })
        assertTrue(seen.all { it.header("Authorization") == "Bearer fixture-ingress" })
        assertTrue(seen.all { it.header("X-Guardian-Account-Session") == null })
    }

    @Test
    fun mismatchedWireReceiptCannotRotateAccessOrQualifyHandoff() {
        val wire = ScoutHostedAuthService({ request ->
            ScoutHostedWireReply("https://wrong.example/".toHttpUrl(), 200,
                """{"token_type":"Bearer","access_token":"fixture-other","expires_in":60}""".encodeToByteArray(), "edge-consumed", null)
        }) { 10L }
        assertSame(ScoutHostedAuthResult.InvalidResponse, wire.refresh(profile, stored))
    }

    @Test fun accountLogoutUsesThePairOnlyOnExactRoutesAndProbesOnceAfterAcceptance() {
        val account = ScoutAccountSession(scope, "fixture-account", "fixture-user", 100_000L)
        val sent = mutableListOf<Request>()
        var revoked = false
        var admission: String? = "edge-consumed"
        val service = ScoutHostedAuthService({ request ->
            sent += request
            assertTrue(ScoutHostedAuthProtocol.permits(request))
            if (request.method == "POST") ScoutHostedWireReply(request.url, if (revoked) 200 else 503, byteArrayOf(), null, null)
            else ScoutHostedWireReply(request.url, 401, byteArrayOf(), admission, null)
        }) { 10L }
        assertEquals(ScoutHostedLogoutReceipt.Unconfirmed, service.logout(profile, account, access))
        assertEquals(listOf("POST"), sent.map { it.method })
        revoked = true
        assertEquals(ScoutHostedLogoutReceipt.ProtectedDenial, service.logout(profile, account, access))
        assertEquals(listOf("POST", "POST", "GET"), sent.map { it.method })
        assertEquals(listOf("/api/auth/logout", "/api/auth/logout", "/api/chat/threads"), sent.map { it.url.encodedPath })
        for (request in sent) {
            assertEquals("Bearer fixture-ingress", request.header("Authorization"))
            assertEquals("fixture-account", request.header("X-Guardian-Account-Session"))
            assertNull(request.header("X-API-Key"))
            assertNull(request.header("Cookie"))
        }

        admission = null
        assertEquals(ScoutHostedLogoutReceipt.Accepted, service.logout(profile, account, access))
        val calls = sent.size
        assertEquals(ScoutHostedLogoutReceipt.Unconfirmed, service.logout(profile, account, ScoutHostedAccess(scope, "expired", 10L)))
        assertEquals(ScoutHostedLogoutReceipt.Unconfirmed, service.logout(profile.copy(id = UUID(0, 8)), account, access))
        assertEquals(calls, sent.size)
        assertFalse(ScoutHostedAuthProtocol.permits(sent.last().newBuilder().removeHeader("X-Guardian-Account-Session").build()))
        assertFalse(ScoutHostedAuthProtocol.permits(sent.last().newBuilder().addHeader("X-Guardian-Account-Session", "second").build()))
    }

    private fun fields(request: Request): Map<String, String> {
        val form = request.body as FormBody
        return (0 until form.size).associate { form.name(it) to form.value(it) }
    }

    private fun wire(request: Request, body: String, admission: String? = null, issued: String? = null) =
        ScoutHostedWireReply(request.url, 200, body.encodeToByteArray(), admission, issued)
}
