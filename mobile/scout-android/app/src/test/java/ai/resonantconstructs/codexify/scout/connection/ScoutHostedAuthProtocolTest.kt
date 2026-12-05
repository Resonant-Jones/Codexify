package ai.resonantconstructs.codexify.scout.connection

import java.util.UUID
import okhttp3.FormBody
import okhttp3.HttpUrl.Companion.toHttpUrl
import okio.Buffer
import org.junit.Assert.*
import org.junit.Test

class ScoutHostedAuthProtocolTest {
    private val profile = ScoutEndpointProfile(UUID(0, 1), "Preview", "https://PREVIEW.CODEXIFY.SPACE:443/",
        ScoutTransport.custom, ScoutAuthMode.remoteSession)
    private val proofID = UUID(0, 2)
    private val scope = ScoutEndpointIdentity.from(profile)!!.scope
    private val access = ScoutHostedAccess(scope, "fixture-ingress", 10_000L)

    @Test
    fun hostedAttemptsRequireExactlyTheHostedRootAndExplicitMode() {
        assertTrue(ScoutHostedAuthProtocol.supports(profile))
        for (invalid in listOf(
            profile.copy(authenticationMode = ScoutAuthMode.localAPIKey),
            profile.copy(baseURL = "https://personal.example/"),
            profile.copy(baseURL = "https://preview.codexify.space.test/"),
            profile.copy(baseURL = "https://preview.codexify.space/scout"),
            profile.copy(baseURL = "https://preview.codexify.space:8443/"),
        )) {
            assertNull(ScoutHostedAuthProtocol.beginAccess(invalid, 10L))
            assertNull(ScoutHostedAuthProtocol.beginHandoff(invalid, 10L))
        }
    }

    @Test
    fun accessUsesPinnedPublicRegistrationAndS256WithoutCredentialHeaders() {
        val attempt = accessAttempt()
        val authorize = attempt.authorizationURL
        assertEquals("resonant-constructs.cloudflareaccess.com", authorize.host)
        assertEquals("/cdn-cgi/access/oauth/authorization", authorize.encodedPath)
        assertEquals("code", authorize.queryParameter("response_type"))
        assertEquals("https://preview.codexify.space", authorize.queryParameter("resource"))
        assertEquals(callbackBase, authorize.queryParameter("redirect_uri"))
        assertEquals("S256", authorize.queryParameter("code_challenge_method"))
        assertEquals(challenge, authorize.queryParameter("code_challenge"))
        assertEquals(state, authorize.queryParameter("state"))
        val exchange = attempt.exchange(profile, callback("fixture%2Bcode"), 11L) as ScoutHostedExchange.Prepared
        assertEquals("POST", exchange.request.method)
        assertEquals("/cdn-cgi/access/oauth/token", exchange.request.url.encodedPath)
        assertEquals(authorize.host, exchange.request.url.host)
        assertNull(exchange.request.header("Authorization"))
        assertNull(exchange.request.header("Cookie"))
        val body = exchange.request.body as FormBody
        val fields = (0 until body.size).associate { body.name(it) to body.value(it) }
        assertEquals(mapOf("grant_type" to "authorization_code", "client_id" to authorize.queryParameter("client_id"),
            "redirect_uri" to callbackBase, "code" to "fixture+code", "code_verifier" to verifier,
            "resource" to "https://preview.codexify.space"), fields)
        assertRejected(ScoutHostedAuthFailure.StaleAttempt, attempt.exchange(profile, callback("again"), 12L))
    }

    @Test
    fun exactCallbackAndProfileBindingRejectAmbiguityAndExpire() {
        for (bad in listOf(
            callback("code").replace("access-callback", "lookalike"),
            callback("code") + "#fragment",
            callback("code") + "&%73tate=$state",
            callback("code") + "&code=second",
            callback("code").replace("access-callback?", "access-callback/?"),
            callback("code").replace("access-callback?", "access-callback:443?"),
            callback("code").replace("access-callback?", "user@access-callback?"),
            callback("code").replace(state, "A".repeat(43)),
        )) {
            val attempt = accessAttempt()
            assertRejected(ScoutHostedAuthFailure.InvalidCallback, attempt.exchange(profile, bad, 11L))
            assertRejected(ScoutHostedAuthFailure.StaleAttempt, attempt.exchange(profile, callback("code"), 12L))
        }
        assertRejected(ScoutHostedAuthFailure.AuthorizationRejected,
            accessAttempt().exchange(profile, callback("code") + "&error=denied", 11L))
        assertRejected(ScoutHostedAuthFailure.StaleAttempt, accessAttempt().exchange(profile, callback("code"), 600_010L))
        assertRejected(ScoutHostedAuthFailure.StaleAttempt,
            accessAttempt().exchange(profile.copy(id = UUID(0, 3)), callback("code"), 11L))
    }

    @Test
    fun guardianHandoffRequiresScopedIngressAndCorrelatedQualification() {
        val attempt = handoff()
        val authorize = attempt.browserURL
        assertEquals("preview.codexify.space", authorize.host)
        assertEquals("/login", authorize.encodedPath)
        assertEquals(setOf("scout_state", "scout_challenge", "scout_attempt"), authorize.queryParameterNames)
        assertEquals(challenge, authorize.queryParameter("scout_challenge"))
        assertEquals(proofID.toString(), authorize.queryParameter("scout_attempt"))
        val qualification = attempt.qualification(profile, access, 11L, begin = true)!!
        assertEquals("PUT", qualification.method)
        assertEquals("/api/auth/scout/qualification/$proofID", qualification.url.encodedPath)
        assertEquals("Bearer fixture-ingress", qualification.header("Authorization"))
        assertNull(qualification.header("X-Guardian-Account-Session"))
        assertNull(qualification.header("X-API-Key"))
        val reply = """{"attempt_id":"$proofID","stages":{}}""".encodeToByteArray()
        assertEquals(ScoutHostedAdmission.EdgeConsumed,
            attempt.acceptQualification(profile, 11L, qualification.url, 200, "edge-consumed", reply))
        assertEquals(ScoutHostedAdmission.OpaqueForwarded,
            attempt.acceptQualification(profile, 11L, qualification.url, 200, "opaque-forwarded", reply))
        for (invalid in listOf(null, "other")) {
            assertNull(attempt.acceptQualification(profile, 11L, qualification.url, 200, invalid, reply))
        }
        assertNull(attempt.acceptQualification(profile, 11L, "https://other.example/".toHttpUrl(), 200, "edge-consumed", reply))
        assertNull(attempt.acceptQualification(profile, 11L, qualification.url, 200, "edge-consumed",
            """{"attempt_id":"${UUID(0, 3)}","stages":{}}""".encodeToByteArray()))
        assertNull(attempt.qualification(profile.copy(id = UUID(0, 3)), access, 11L, begin = true))
        assertNull(attempt.qualification(profile, access, 10_000L, begin = true))

        val code = "k".repeat(43)
        val exchange = (attempt.exchange(profile, callback(code), access, 12L) as ScoutHostedExchange.Prepared).request
        assertEquals("/api/auth/scout/exchange", exchange.url.encodedPath)
        assertEquals("Bearer fixture-ingress", exchange.header("Authorization"))
        assertEquals(proofID.toString(), exchange.header(ScoutHostedAuthProtocol.ATTEMPT_HEADER))
        assertNull(exchange.header("X-Guardian-Account-Session"))
        assertEquals("""{"code":"$code","verifier":"$verifier"}""",
            Buffer().also { exchange.body!!.writeTo(it) }.readUtf8())
        assertRejected(ScoutHostedAuthFailure.InvalidCallback, qualifiedHandoff().exchange(profile, callback("short"), access, 12L))
        assertRejected(ScoutHostedAuthFailure.InvalidCallback, qualifiedHandoff().exchange(profile, callback(code) + "&extra=x", access, 12L))
        assertRejected(ScoutHostedAuthFailure.QualificationRequired, handoff().exchange(profile, callback(code), access, 12L))
        assertRejected(ScoutHostedAuthFailure.IngressRequired, handoff().exchange(profile, callback(code), access, 10_000L))
    }

    @Test
    fun accessAndNativeSessionDecodingKeepCredentialClassesAndExpirySeparate() {
        val payload = """{"access_token":"fixture-ingress","token_type":"Bearer","refresh_token":"fixture-renewal","expires_in":30.5}"""
        val stored = ScoutHostedAuthProtocol.decodeAccess(profile, payload.encodeToByteArray(), 10L)!!
        assertEquals(scope, stored.admission.scope)
        assertEquals(30_510L, stored.admission.expiresAtMillis)
        assertEquals("fixture-renewal", stored.refreshToken)
        val refreshless = payload.replace("," + "\"refresh_token\":\"fixture-renewal\"", "")
        assertEquals("old-fixture", ScoutHostedAuthProtocol.decodeAccess(profile, refreshless.encodeToByteArray(), 10L, "old-fixture")!!.refreshToken)
        for (invalid in listOf(payload.replace("Bearer", "Basic"), payload.replace("30.5", "0"),
            payload.replace("30.5", "1e99"), payload.replace("30.5", "\"30.5\""), payload.replace("fixture-renewal", ""))) {
            assertNull(ScoutHostedAuthProtocol.decodeAccess(profile, invalid.encodeToByteArray(), 10L))
        }
        val account = """{"token":"fixture-session","user_id":"fixture-account","expires_at":31}""".encodeToByteArray()
        val session = ScoutHostedAuthProtocol.decodeSession(profile, 200, "true", account, 10L)!!
        assertEquals(scope, session.scope)
        assertEquals("fixture-account", session.userID)
        assertEquals(31_000L, session.expiresAtMillis)
        assertNotEquals(stored.admission.token, session.token)
        assertNull(ScoutHostedAuthProtocol.decodeSession(profile, 200, null, account, 10L))
        assertNull(ScoutHostedAuthProtocol.decodeSession(profile, 401, "true", account, 10L))
        assertNull(ScoutHostedAuthProtocol.decodeSession(profile, 200, "true", account, 31_000L))
        assertNull(ScoutHostedAuthProtocol.decodeSession(profile, 200, "true", payload.encodeToByteArray(), 10L))
    }

    private fun accessAttempt() = ScoutHostedAuthProtocol.beginAccess(profile, 10L, entropy())!!
    private fun handoff() = ScoutHostedAuthProtocol.beginHandoff(profile, 10L, proofID, entropy())!!
    private fun qualifiedHandoff() = handoff().also { attempt ->
        val request = checkNotNull(attempt.qualification(profile, access, 11L, begin = true))
        checkNotNull(attempt.acceptQualification(profile, 11L, request.url, 200, "edge-consumed",
            """{"attempt_id":"$proofID","stages":{}}""".encodeToByteArray()))
    }

    private fun callback(code: String) = "$callbackBase?state=$state&code=$code"

    private fun entropy(): (Int) -> ByteArray {
        var stateCall = true
        return { size ->
            val offset = if (stateCall) 1 else 0
            stateCall = false
            ByteArray(size) { (it + offset).toByte() }
        }
    }

    private fun assertRejected(reason: ScoutHostedAuthFailure, result: ScoutHostedExchange) {
        assertEquals(ScoutHostedExchange.Rejected(reason), result)
        assertFalse(result.toString().contains("fixture"))
    }

    private companion object {
        const val callbackBase = "ai.resonantconstructs.codexify.scout://access-callback"
        const val state = "AQIDBAUGBwgJCgsMDQ4PEBESExQVFhcYGRobHB0eHyA"
        const val verifier = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8"
        const val challenge = "6oZqdX5MOLq_qBJ8vppAnT4fk6AP8UiP9zX8-Rev_9A"
    }
}
