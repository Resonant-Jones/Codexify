package ai.resonantconstructs.codexify.scout.connection

import java.util.UUID
import org.junit.Assert.*
import org.junit.Test

class ScoutConnectionPolicyTest {
    private val id = UUID.fromString("10000000-0000-4000-8000-000000000001")
    private val other = UUID.fromString("10000000-0000-4000-8000-000000000002")
    private val local = ScoutEndpointProfile(id, "Home", "https://home.example/scout",
        ScoutTransport.custom, ScoutAuthMode.localAPIKey)
    private val remote = local.copy(authenticationMode = ScoutAuthMode.remoteSession)
    private val hosted = remote.copy(baseURL = "https://preview.codexify.space")
    private val now = 5000L
    private fun scope(p: ScoutEndpointProfile) = ScoutEndpointIdentity.from(p)!!.scope
    private fun key(p: ScoutEndpointProfile) = ScoutLocalAPIKey(scope(p), "dummy-key")
    private fun account(p: ScoutEndpointProfile, expiry: Long = now + 1) =
        ScoutAccountSession(scope(p), "dummy-account", "dummy-user", expiry)
    private fun grant(p: ScoutEndpointProfile, expiry: Long = now + 1) =
        ScoutHostedAccess(scope(p), "dummy-admission", expiry)

    private fun prepare(
        p: ScoutEndpointProfile, url: String = p.baseURL + "/api/chat/threads",
        requestID: UUID = p.id, mode: ScoutAuthMode = p.authenticationMode,
        key: ScoutLocalAPIKey? = null, session: ScoutAccountSession? = null, access: ScoutHostedAccess? = null,
    ) = ScoutRequestAuthPolicy.prepare(p, requestID, url, mode, now, key, session, access)

    private fun denied(reason: ScoutAuthFailure, result: ScoutAuthPreparation) =
        assertEquals(ScoutAuthPreparation.Rejected(reason), result)

    private fun headers(result: ScoutAuthPreparation) = (result as ScoutAuthPreparation.Prepared).headers

    @Test fun canonicalIdentityPreservesBasePathAndExplicitPort() {
        for ((base, expected) in listOf(
            " HTTPS://HOME.Example:443/scout/v1/ " to "https://home.example",
            "https://home.example:8443/scout/v1/" to "https://home.example:8443",
            "https://[::1]:8443/scout/v1/" to "https://[::1]:8443",
        )) {
            val identity = ScoutEndpointIdentity.from(local.copy(baseURL = base))!!
            assertEquals(ScoutCredentialScope(id, expected), identity.scope)
            assertEquals("/scout/v1/", identity.basePath)
        }
    }

    @Test fun invalidBasesFailBeforeSelection() {
        for (base in listOf("", "node", "https://", "https:///path", "https://bad host",
            "http://node", "https://user@node", "https://user:pw@node", "https://@node",
            "https://node/path?", "https://node/#fragment", "https://bad_node", "https://node:bad",
            "https://node:", "https://node:0", "https://node:65536")) {
            denied(ScoutAuthFailure.InvalidEndpoint, prepare(local.copy(baseURL = base)))
        }
    }

    @Test fun targetAndRequestBindingCheckedEvenWithoutCredentials() {
        for (target in listOf("/relative", "http://home.example", "https://user@home.example"))
            denied(ScoutAuthFailure.InvalidTarget, prepare(local, url = target))
        for (target in listOf("https://other.example", "https://home.example:9443"))
            denied(ScoutAuthFailure.WrongOrigin, prepare(local, url = target))
        denied(ScoutAuthFailure.WrongProfile, prepare(local, requestID = other))
        denied(ScoutAuthFailure.ModeMismatch, prepare(local, mode = ScoutAuthMode.remoteSession))
        val prepared = prepare(local, url = "https://HOME.example:443/scout/health?q=ready") as ScoutAuthPreparation.Prepared
        assertEquals(scope(local), prepared.scope)
        assertEquals("/scout/health", prepared.target.path)
    }

    @Test fun transportNeverChoosesTheMode() {
        for (label in ScoutTransport.values()) {
            val p = local.copy(transport = label)
            assertEquals(emptyMap<String, String>(), headers(prepare(p)))
            assertEquals(mapOf("X-API-Key" to "dummy-key"), headers(prepare(p, key = key(p))))
            denied(ScoutAuthFailure.SessionRequired, prepare(p.copy(authenticationMode = ScoutAuthMode.remoteSession)))
        }
    }

    @Test fun localKeysAreOptionalScopedAndHeaderSafe() {
        assertTrue(headers(prepare(local, key = ScoutLocalAPIKey(scope(local), "  "))).isEmpty())
        denied(ScoutAuthFailure.InvalidKey, prepare(local, key = ScoutLocalAPIKey(scope(local), "dummy\r\nkey")))
        denied(ScoutAuthFailure.WrongProfile, prepare(local, key = key(local.copy(id = other))))
        denied(ScoutAuthFailure.WrongOrigin, prepare(local, key = key(hosted)))
    }

    @Test fun incompatibleSelectorsNeverMixOrDowngrade() {
        denied(ScoutAuthFailure.IncompatibleCredentials, prepare(local, key = key(local), session = account(local)))
        denied(ScoutAuthFailure.IncompatibleCredentials, prepare(local, access = grant(local)))
        denied(ScoutAuthFailure.IncompatibleCredentials, prepare(remote, key = key(remote)))
        denied(ScoutAuthFailure.IncompatibleCredentials, prepare(hosted, key = key(hosted), session = account(hosted), access = grant(hosted)))
    }

    @Test fun personalSessionIsOnlyBearerEvenOnHealth() {
        for (path in listOf("/scout/health", "/scout/api/chat/threads")) {
            assertEquals(mapOf("Authorization" to "Bearer dummy-account"),
                headers(prepare(remote, url = "https://home.example$path", session = account(remote))))
        }
    }

    @Test fun remoteRequestsRequireLiveScopedAccountSubject() {
        for (p in listOf(remote, hosted)) {
            denied(ScoutAuthFailure.SessionRequired, prepare(p))
            denied(ScoutAuthFailure.ExpiredSession, prepare(p, session = account(p, now)))
            denied(ScoutAuthFailure.WrongProfile, prepare(p, session = account(p.copy(id = other))))
            denied(ScoutAuthFailure.WrongOrigin, prepare(p, session = account(p.copy(baseURL = "https://another.example"))))
            for ((token, user) in listOf("" to "user", "bad\nvalue" to "user", "valid" to "")) {
                denied(ScoutAuthFailure.InvalidSession,
                    prepare(p, session = ScoutAccountSession(scope(p), token, user, now + 1)))
            }
        }
    }

    @Test fun hostedProtectedRequestSeparatesAdmissionAndAccount() {
        val p = hosted.copy(baseURL = "https://PREVIEW.codexify.space:443/")
        assertEquals(mapOf("Authorization" to "Bearer dummy-admission", "X-Guardian-Account-Session" to "dummy-account"),
            headers(prepare(p, url = hosted.baseURL + "/api/health/llm", session = account(p), access = grant(p))))
    }

    @Test fun hostedHealthRequiresBothButSendsOnlyAdmission() {
        for (path in listOf("/health", "/health?detail=1", "/health/", "/%68ealth")) {
            val url = hosted.baseURL + path
            denied(ScoutAuthFailure.SessionRequired, prepare(hosted, url, access = grant(hosted)))
            denied(ScoutAuthFailure.AccessRequired, prepare(hosted, url, session = account(hosted)))
            assertEquals(mapOf("Authorization" to "Bearer dummy-admission"),
                headers(prepare(hosted, url, session = account(hosted), access = grant(hosted))))
        }
    }

    @Test fun accessMustBeValidLiveAndIndependentlyScoped() {
        val session = account(hosted)
        denied(ScoutAuthFailure.AccessRequired, prepare(hosted, session = session))
        denied(ScoutAuthFailure.ExpiredAccess, prepare(hosted, session = session, access = grant(hosted, now)))
        denied(ScoutAuthFailure.WrongProfile, prepare(hosted, session = session, access = grant(hosted.copy(id = other))))
        denied(ScoutAuthFailure.WrongOrigin, prepare(hosted, session = session, access = grant(remote)))
        denied(ScoutAuthFailure.InvalidAccess, prepare(hosted, session = session,
            access = ScoutHostedAccess(scope(hosted), "bad token", now + 1)))
    }

    @Test fun hostedCompositionRequiresExactOriginAndRootBase() {
        val nested = hosted.copy(baseURL = hosted.baseURL + "/scout")
        denied(ScoutAuthFailure.UnsupportedHostedEndpoint, prepare(nested, session = account(nested), access = grant(nested)))
        for (url in listOf("https://x.preview.codexify.space", "https://preview.codexify.space.example",
            "https://home.example/preview.codexify.space", hosted.baseURL + ":8443")) {
            val p = hosted.copy(baseURL = url)
            denied(ScoutAuthFailure.IncompatibleCredentials, prepare(p, session = account(p), access = grant(p)))
            assertEquals(mapOf("Authorization" to "Bearer dummy-account"), headers(prepare(p, session = account(p))))
        }
    }

    @Test fun preparationAndRejectionDiagnosticsDoNotDiscloseCredentials() {
        val material = "dummy-private-material"
        val credential = ScoutLocalAPIKey(scope(local), material)
        val accepted = prepare(local, key = credential)
        val rejected = prepare(remote, key = credential)
        assertTrue(accepted is ScoutAuthPreparation.Prepared)
        denied(ScoutAuthFailure.IncompatibleCredentials, rejected)
        for (value in listOf(credential, accepted, rejected,
            ScoutAccountSession(scope(remote), material, "user", now + 1),
            ScoutHostedAccess(scope(hosted), material, now + 1))) {
            assertFalse(value.toString().contains(material))
        }
    }
}
